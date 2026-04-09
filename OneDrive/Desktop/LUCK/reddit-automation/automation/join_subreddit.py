"""
join_subreddit.py — Subreddit Join Automation
===============================================
Automates joining a subreddit for an authenticated Reddit user.

Flow:
  1. Load saved session/cookies for the specified username
  2. Login if session has expired
  3. Navigate to the subreddit's page
  4. Detect subreddit type (public / private / restricted / banned)
  5. Click the "Join" button if available
  6. Verify join was successful

Handles edge cases:
  - Private subreddits (returns descriptive error)
  - Restricted subreddits (request to join)
  - Already joined (idempotent — returns success)
  - Banned/quarantined subreddits
"""

import logging
import asyncio

from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

from utils.browser import (
    create_browser_context,
    save_session,
    get_session_path,
    human_delay,
    close_browser,
)
from utils.helpers import (
    retry_async,
    validate_username,
    validate_subreddit_name,
    SubredditError,
    LoginError,
    SessionError,
    RedditAutomationError,
    proxy_rotator,
)

logger = logging.getLogger("reddit_automation.join_subreddit")

REDDIT_BASE_URL = "https://www.reddit.com"
REDDIT_LOGIN_URL = "https://www.reddit.com/login/"


@retry_async(
    max_attempts=2,
    delay_seconds=3.0,
    # Only retry on base automation errors (network/timeout/selector failures).
    # SessionError, SubredditError, LoginError are unrecoverable — skip retrying them.
    exceptions=(RedditAutomationError,),
)
async def join_subreddit(
    username: str,
    subreddit: str,
    password: str = None,
    headless: bool = True,
) -> dict:
    """
    Join a Reddit subreddit as the specified user.

    Args:
        username:  Reddit username (must have a saved session or provide password)
        subreddit: Name of the subreddit to join (with or without 'r/' prefix)
        password:  Password for login if session is expired (optional)
        headless:  Run browser headlessly

    Returns:
        dict with keys: subreddit, joined (bool), status, message

    Raises:
        SessionError:    If no session exists and no password provided
        SubredditError:  If subreddit is private, banned, or not found
        LoginError:      If login fails
    """
    # ── Validate inputs ─────────────────────────────────────────────────────
    ok, msg = validate_username(username)
    if not ok:
        raise RedditAutomationError(f"Invalid username: {msg}")

    # Normalize subreddit name (strip 'r/' prefix if present)
    subreddit = subreddit.lstrip('r/').lstrip('R/')
    ok, msg = validate_subreddit_name(subreddit)
    if not ok:
        raise SubredditError(f"Invalid subreddit name: {msg}")

    logger.info(f"Joining r/{subreddit} as u/{username}")

    session_path = str(get_session_path(username))
    proxy = proxy_rotator.get_next()

    async with async_playwright() as playwright:
        browser, context = await create_browser_context(
            playwright,
            proxy=proxy,
            storage_state_path=session_path,
            headless=headless,
        )
        page: Page = await context.new_page()

        try:
            # ── Step 1: Check if session is valid ───────────────────────────
            logger.info("Verifying session validity...")
            session_valid = await _is_session_valid(page)

            if not session_valid:
                logger.warning(f"Session for '{username}' is invalid/expired.")
                if not password:
                    raise SessionError(
                        f"No valid session for '{username}' and no password provided. "
                        "Call the /create-account API first or provide the password."
                    )
                # Attempt to log in with credentials
                logger.info(f"Attempting login for '{username}'...")
                await _login(page, username, password)
                # Save the refreshed session
                await save_session(context, username)

            # ── Step 2: Navigate to subreddit page ──────────────────────────
            subreddit_url = f"{REDDIT_BASE_URL}/r/{subreddit}/"
            logger.info(f"Navigating to {subreddit_url}...")
            await page.goto(subreddit_url, wait_until="domcontentloaded", timeout=30000)
            await human_delay(2000, 3500)

            # ── Step 3: Detect subreddit type ────────────────────────────────
            sub_type = await _detect_subreddit_type(page)
            logger.info(f"Subreddit type detected: {sub_type}")

            if sub_type == "banned":
                raise SubredditError(f"r/{subreddit} has been banned by Reddit.")
            if sub_type == "not_found":
                raise SubredditError(f"r/{subreddit} does not exist.")
            if sub_type == "quarantined":
                # Accept the quarantine warning before proceeding
                await _accept_quarantine_warning(page)

            # ── Step 4: Check if already joined ──────────────────────────────
            already_joined = await _is_already_joined(page)
            if already_joined:
                logger.info(f"Already a member of r/{subreddit}")
                return {
                    "subreddit": subreddit,
                    "joined": True,
                    "status": "success",
                    "message": f"Already a member of r/{subreddit}",
                }

            # ── Step 5: Handle private subreddits ────────────────────────────
            if sub_type == "private":
                raise SubredditError(
                    f"r/{subreddit} is private. Cannot join without an invitation."
                )

            # ── Step 6: Click Join button ─────────────────────────────────────
            logger.info(f"Clicking Join button for r/{subreddit}...")
            joined = await _click_join_button(page, subreddit, sub_type)

            if joined:
                # Update session after join
                await save_session(context, username)
                logger.info(f"✓ Successfully joined r/{subreddit}")
                return {
                    "subreddit": subreddit,
                    "joined": True,
                    "status": "success",
                    "message": f"Successfully joined r/{subreddit}",
                }
            else:
                raise SubredditError(f"Failed to join r/{subreddit} — Join button not found or click failed.")

        except (SubredditError, SessionError, LoginError):
            raise  # Re-raise specific errors without wrapping
        except PlaywrightTimeoutError as e:
            raise RedditAutomationError(f"Page timeout while joining subreddit: {e}")
        except Exception as e:
            logger.error(f"Unexpected error joining subreddit: {type(e).__name__}: {e}")
            raise RedditAutomationError(f"Failed to join r/{subreddit}: {e}")
        finally:
            await close_browser(browser)


# ─── Helper Functions ─────────────────────────────────────────────────────────

async def _is_session_valid(page: Page) -> bool:
    """
    Check if the current session (cookies) is valid by hitting Reddit's homepage
    and checking if the user is logged in.
    """
    try:
        await page.goto(REDDIT_BASE_URL, wait_until="domcontentloaded", timeout=15000)
        await human_delay(1000, 2000)

        # Look for indicators of a logged-in state
        # Reddit shows user menu button / profile icon when logged in
        logged_in_selectors = [
            '[aria-label="Profile"]',
            '[data-testid="user-drawer-header"]',
            'a[href*="/user/"]',
            '#UserDrawerButton',
            '[id*="user-account"]',
        ]
        for selector in logged_in_selectors:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                return True

        # Check URL — if redirected to login, session is invalid
        if "login" in page.url:
            return False

        return False
    except Exception as e:
        logger.debug(f"Session check failed: {e}")
        return False


async def _login(page: Page, username: str, password: str) -> None:
    """Log in to Reddit using username and password."""
    logger.info(f"Logging in as '{username}'...")
    await page.goto(REDDIT_LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
    await human_delay(1500, 2500)

    # Fill username
    try:
        await page.wait_for_selector('input[name="username"], input[id="loginUsername"], input[placeholder*="Username" i]', timeout=10000)
        await page.fill('input[name="username"], input[id="loginUsername"]', "")
        from utils.browser import human_type
        await human_type(page, 'input[name="username"], input[id="loginUsername"]', username)
        await human_delay(300, 700)

        # Fill password
        await human_type(page, 'input[name="password"], input[type="password"]', password)
        await human_delay(500, 1000)

        # Click login button
        await page.click('button[type="submit"]:has-text("Log In"), button:has-text("Log In"), button[type="submit"]')
        await human_delay(3000, 5000)

        # Verify login success
        if "login" in page.url.lower():
            raise LoginError(f"Login failed for '{username}' — still on login page after submission")

        logger.info(f"Login successful for '{username}'")

    except LoginError:
        raise
    except Exception as e:
        raise LoginError(f"Login automation failed: {e}")


async def _detect_subreddit_type(page: Page) -> str:
    """
    Detect the type of subreddit being viewed.

    Returns:
        'public', 'private', 'restricted', 'quarantined', 'banned', or 'not_found'
    """
    current_url = page.url
    content = await page.content()

    # Check for 404 / not found
    if "404" in current_url or "page not found" in content.lower():
        return "not_found"

    # Banned subreddit
    if "this community has been banned" in content.lower() or "banned" in page.url:
        return "banned"

    # Quarantined subreddit
    quarantine_selectors = [
        '[data-testid="quarantine-warning"]',
        '#quarantine',
    ]
    for sel in quarantine_selectors:
        if await page.query_selector(sel):
            return "quarantined"
    if "quarantined" in content.lower() and "continue" in content.lower():
        return "quarantined"

    # Private subreddit (locked to outsiders)
    private_indicators = [
        "this community is private",
        "you must be invited",
        "private community",
    ]
    for indicator in private_indicators:
        if indicator in content.lower():
            return "private"

    # Restricted subreddit (can join but not post without mod approval)
    if "restricted" in content.lower() or "Restricted" in content:
        return "restricted"

    return "public"


async def _accept_quarantine_warning(page: Page) -> None:
    """Click through the quarantine warning to access the subreddit."""
    try:
        continue_btn_selectors = [
            'button:has-text("Yes, I")',
            'button:has-text("Continue")',
            '#quarantine-optout',
            'button[data-testid="age-gate-older-button"]',
        ]
        for selector in continue_btn_selectors:
            btn = await page.query_selector(selector)
            if btn:
                await btn.click()
                await human_delay(1500, 2500)
                return
        logger.warning("Could not find quarantine accept button")
    except Exception as e:
        logger.warning(f"Quarantine warning bypass failed: {e}")


async def _is_already_joined(page: Page) -> bool:
    """Check if the current user has already joined the subreddit."""
    try:
        # Reddit shows "Joined" state on the button
        joined_indicators = [
            'button:has-text("Joined")',
            'button[aria-label*="Leave"]',
            '[data-testid="subreddit-header-leave-button"]',
        ]
        for selector in joined_indicators:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                return True
        return False
    except Exception:
        return False


async def _click_join_button(page: Page, subreddit: str, sub_type: str) -> bool:
    """
    Find and click the Join button.
    For restricted subreddits, a 'Request to Join' button may appear instead.
    """
    join_selectors = [
        'button:has-text("Join")',
        '[data-testid="subreddit-header-join-button"]',
        'button[aria-label*="Join"]',
        '.header-subreddit-info button:has-text("Join")',
        'button.actionButton:has-text("Join")',
    ]

    request_selectors = [
        'button:has-text("Request to Join")',
        'button:has-text("Request")',
    ]

    # For restricted subreddits, try request buttons first
    if sub_type == "restricted":
        for selector in request_selectors:
            try:
                btn = await page.query_selector(selector)
                if btn and await btn.is_visible():
                    await human_delay(500, 1000)
                    await btn.click()
                    await human_delay(2000, 3000)
                    logger.info(f"Sent join request to restricted r/{subreddit}")
                    return True
            except Exception:
                continue

    # Standard Join button
    for selector in join_selectors:
        try:
            btn = await page.query_selector(selector)
            if btn and await btn.is_visible():
                await human_delay(500, 1200)
                await btn.click()
                await human_delay(2000, 3500)
                # Verify the button changed to "Joined"
                joined = await _is_already_joined(page)
                return joined
        except Exception:
            continue

    return False
