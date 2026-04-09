"""
create_post.py — Reddit Post Creation Automation
=================================================
Automates the creation of a text post in a specified subreddit.

Flow:
  1. Load saved session for the authenticated user
  2. Navigate to the subreddit's post creation page
  3. Select "Text" post type
  4. Fill in the post title and content body
  5. Submit the post
  6. Extract and return the new post URL

Requirements:
  - User must be a member of the subreddit
  - User must have a valid saved session (created via /create-account API)
  - Subreddit must allow text posts
"""

import logging
import asyncio
import re

from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

from utils.browser import (
    create_browser_context,
    save_session,
    get_session_path,
    human_delay,
    human_type,
    close_browser,
)
from utils.helpers import (
    retry_async,
    validate_subreddit_name,
    validate_post_content,
    PostError,
    SessionError,
    SubredditError,
    RedditAutomationError,
    proxy_rotator,
)

logger = logging.getLogger("reddit_automation.create_post")

REDDIT_BASE_URL = "https://www.reddit.com"
REDDIT_SUBMIT_URL = "https://www.reddit.com/r/{subreddit}/submit"


@retry_async(
    max_attempts=2,
    delay_seconds=5.0,
    # Only retry on base automation errors (network/timeout/selector failures).
    # PostError, SubredditError, SessionError are unrecoverable — skip retrying them.
    exceptions=(RedditAutomationError,),
)
async def create_reddit_post(
    username: str,
    subreddit: str,
    title: str,
    content: str,
    headless: bool = True,
) -> dict:
    """
    Create a text post in the specified subreddit as the authenticated user.

    Args:
        username:  Reddit username (must have a saved session)
        subreddit: Target subreddit name (with or without 'r/' prefix)
        title:     Post title (max 300 chars)
        content:   Post body text
        headless:  Run browser headlessly

    Returns:
        dict with keys: status, post_url, subreddit, title

    Raises:
        SessionError:  If no valid session exists for username
        SubredditError: If subreddit is invalid or posting not allowed
        PostError:     If post submission fails
    """
    # ── Validate inputs ─────────────────────────────────────────────────────
    subreddit = subreddit.lstrip('r/').lstrip('R/')
    ok, msg = validate_subreddit_name(subreddit)
    if not ok:
        raise SubredditError(f"Invalid subreddit: {msg}")

    ok, msg = validate_post_content(title, content)
    if not ok:
        raise PostError(f"Post validation failed: {msg}")

    title = title.strip()
    content = content.strip()

    logger.info(f"Creating post in r/{subreddit} as u/{username} | Title: '{title[:50]}...'")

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
            # ── Step 1: Navigate to post submission page ─────────────────────
            submit_url = REDDIT_SUBMIT_URL.format(subreddit=subreddit)
            logger.info(f"Navigating to {submit_url}...")
            await page.goto(submit_url, wait_until="domcontentloaded", timeout=30000)
            await human_delay(2000, 3500)

            # ── Step 2: Check if redirected to login ─────────────────────────
            if "login" in page.url.lower() or "register" in page.url.lower():
                raise SessionError(
                    f"No valid session for '{username}'. "
                    "Use the /create-account API first to create and save a session."
                )

            # ── Step 3: Check if subreddit exists and posts are allowed ──────
            await _verify_subreddit_allows_posts(page, subreddit)

            # ── Step 4: Select 'Text' post type ──────────────────────────────
            logger.info("Selecting Text post type...")
            await _select_post_type_text(page)

            # ── Step 5: Fill in the title ─────────────────────────────────────
            logger.info("Filling post title...")
            await _fill_post_title(page, title)

            # ── Step 6: Fill in the content body ─────────────────────────────
            logger.info("Filling post content...")
            await _fill_post_content(page, content)

            # ── Step 7: Submit the post ───────────────────────────────────────
            logger.info("Submitting post...")
            await _submit_post(page)

            # ── Step 8: Extract the new post URL ──────────────────────────────
            logger.info("Extracting post URL...")
            post_url = await _extract_post_url(page)

            if post_url:
                # Refresh session after posting
                await save_session(context, username)
                logger.info(f"✓ Post created successfully: {post_url}")
                return {
                    "status": "posted",
                    "post_url": post_url,
                    "subreddit": subreddit,
                    "title": title,
                }
            else:
                # Try to get error message
                error_msg = await _get_post_error(page)
                raise PostError(f"Post submission did not redirect to post page. Error: {error_msg or 'Unknown'}")

        except (SessionError, SubredditError, PostError):
            raise
        except PlaywrightTimeoutError as e:
            raise PostError(f"Timeout during post creation: {e}")
        except Exception as e:
            logger.error(f"Unexpected error creating post: {type(e).__name__}: {e}")
            raise PostError(f"Failed to create post: {e}")
        finally:
            await close_browser(browser)


# ─── Helper Functions ─────────────────────────────────────────────────────────

async def _verify_subreddit_allows_posts(page: Page, subreddit: str) -> None:
    """Check that the subreddit exists and allows submissions."""
    content = await page.content()

    if "page not found" in content.lower() or "404" in content:
        raise SubredditError(f"r/{subreddit} does not exist")

    if "this community is private" in content.lower():
        raise SubredditError(f"r/{subreddit} is private — you cannot post without membership")

    if "you must be a member" in content.lower() or "you need to join" in content.lower():
        raise SubredditError(f"You must join r/{subreddit} before posting. Use /join-subreddit first.")

    if "submissions are disabled" in content.lower():
        raise SubredditError(f"r/{subreddit} has submissions disabled")

    logger.info(f"Subreddit r/{subreddit} allows posting")


async def _select_post_type_text(page: Page) -> None:
    """
    Select the 'Text' tab on Reddit's post creation page.
    Reddit offers post types: Link, Images, Video, Poll, Text.
    """
    text_tab_selectors = [
        # New Reddit UI tabs
        'button:has-text("Text")',
        '[role="tab"]:has-text("Text")',
        '[data-testid="post-type-text"]',
        'li:has-text("Text")',
        # Self-text specific
        '[value="self"]',
        '#text-post-tab',
    ]

    for selector in text_tab_selectors:
        try:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                await human_delay(400, 800)
                await el.click()
                await human_delay(800, 1500)
                logger.info("Selected 'Text' post type")
                return
        except Exception:
            continue

    # If no tab found, the page may already be in text mode (some subreddits default to it)
    logger.debug("Text tab selector not found — proceeding (may already be in text mode)")


async def _fill_post_title(page: Page, title: str) -> None:
    """Fill the post title field with human-like typing."""
    title_selectors = [
        'textarea[placeholder*="Title"]',
        'textarea[name="title"]',
        'input[placeholder*="Title"]',
        '[data-testid="post-title"]',
        '#post-title',
        '.new-link-form__title textarea',
        'textarea[rows]',  # Reddit often uses a single textarea for title
    ]

    for selector in title_selectors:
        try:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                await el.click()
                await human_delay(300, 600)
                # Clear any existing content then type
                await el.fill("")
                for char in title:
                    await page.keyboard.type(char)
                    await asyncio.sleep(0.04 + (0.12 * (1 if char == ' ' else 0)))
                await human_delay(500, 1000)
                logger.info(f"Post title filled: '{title[:60]}...'")
                return
        except Exception:
            continue

    raise PostError("Could not find the post title field on the submission form")


async def _fill_post_content(page: Page, content: str) -> None:
    """
    Fill the post body/content area.
    Reddit's new editor is a rich text (DraftJS/Lexical) editor.
    We use keyboard input to type into the contenteditable div.
    """
    content_selectors = [
        # Rich text editor
        '[data-testid="post-content-text-area"]',
        '.public-DraftEditor-content',
        '[contenteditable="true"]',
        # Old Reddit / markdown mode
        'textarea[name="text"]',
        'textarea[placeholder*="text" i]',
        '#text-desc',
    ]

    for selector in content_selectors:
        try:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                await el.click()
                await human_delay(400, 800)

                # For contenteditable, use keyboard typing
                if await el.get_attribute("contenteditable") == "true":
                    await page.keyboard.type(content, delay=60)
                else:
                    await el.fill(content)

                await human_delay(600, 1200)
                logger.info("Post content filled successfully")
                return
        except Exception:
            continue

    raise PostError("Could not find the post body/content field on the submission form")


async def _submit_post(page: Page) -> None:
    """Click the submit/post button."""
    submit_selectors = [
        'button:has-text("Post")',
        'button[type="submit"]:has-text("Post")',
        'button:has-text("Submit")',
        '[data-testid="submit-post-button"]',
        '.submit-link-button button',
        'button.subscribe-button',
    ]

    for selector in submit_selectors:
        try:
            btn = await page.query_selector(selector)
            if btn and await btn.is_visible() and await btn.is_enabled():
                await human_delay(700, 1500)
                await btn.click()
                logger.info("Post submit button clicked")
                # Wait for page navigation after submission
                await page.wait_for_load_state("domcontentloaded", timeout=30000)
                await human_delay(2000, 4000)
                return
        except Exception:
            continue

    raise PostError("Could not find or click the post Submit button")


async def _extract_post_url(page: Page) -> str:
    """
    Extract the URL of the newly created post.
    After submission, Reddit redirects to the post's comment page.
    """
    current_url = page.url

    # Pattern: https://www.reddit.com/r/{subreddit}/comments/{post_id}/{slug}/
    reddit_post_pattern = r'https?://(?:www\.)?reddit\.com/r/\w+/comments/\w+/'

    if re.search(reddit_post_pattern, current_url):
        # Normalize URL (remove query params/trailing junk)
        match = re.match(r'(https?://(?:www\.)?reddit\.com/r/\w+/comments/\w+/[^/?#]*)', current_url)
        if match:
            return match.group(1)
        return current_url

    # Fallback: look for canonical link or og:url meta tag
    try:
        og_url = await page.get_attribute('meta[property="og:url"]', "content")
        if og_url and "comments" in og_url:
            return og_url
    except Exception:
        pass

    # Fallback: look for a "view post" link
    try:
        link = await page.query_selector('a[href*="/comments/"]')
        if link:
            href = await link.get_attribute("href")
            if href:
                if href.startswith("/"):
                    return f"{REDDIT_BASE_URL}{href}"
                return href
    except Exception:
        pass

    logger.warning(f"Could not extract clean post URL from: {current_url}")
    return current_url  # Return current URL as best guess


async def _get_post_error(page: Page) -> str:
    """Extract any error messages from the post submission page."""
    try:
        error_selectors = [
            '[class*="error"]',
            '[class*="Error"]',
            '[role="alert"]',
            '.fieldMessage--error',
            '.post-error',
        ]
        for selector in error_selectors:
            elements = await page.query_selector_all(selector)
            for el in elements:
                text = await el.text_content()
                if text and text.strip():
                    return text.strip()
    except Exception:
        pass
    return ""
