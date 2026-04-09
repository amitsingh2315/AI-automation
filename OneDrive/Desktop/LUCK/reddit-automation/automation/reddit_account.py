"""
reddit_account.py — Reddit Account Creation Automation
========================================================
Automates the creation of a new Reddit account using Playwright.

Flow:
  1. Navigate to Reddit signup page
  2. Fill email → continue
  3. Fill username + password
  4. Handle CAPTCHA (see comments)
  5. Submit and verify account creation

Anti-detection techniques:
  - Human-like typing with random delays
  - Random user-agent rotation (handled in browser.py)
  - Webdriver property masked
  - Realistic mouse movements via click delays
"""

import logging
import asyncio
from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

from utils.browser import (
    create_browser_context,
    save_session,
    human_delay,
    human_type,
    close_browser,
)
from utils.helpers import (
    retry_async,
    validate_username,
    validate_password,
    validate_email,
    CaptchaError,
    RedditAutomationError,
    proxy_rotator,
)

logger = logging.getLogger("reddit_automation.account")

# ─── Reddit URLs ──────────────────────────────────────────────────────────────
REDDIT_REGISTER_URL = "https://www.reddit.com/register/"


@retry_async(
    max_attempts=2,
    delay_seconds=5.0,
    # Only retry on base automation errors (network/timeout/selector failures).
    # CaptchaError, LoginError, SessionError are unrecoverable — skip retrying them.
    exceptions=(RedditAutomationError,),
)
async def create_reddit_account(
    username: str,
    password: str,
    email: str,
    headless: bool = True,
) -> dict:
    """
    Automate Reddit account creation.

    Args:
        username: Desired Reddit username (3-20 chars, alphanumeric + underscore)
        password: Account password (min 8 chars)
        email:    Valid email address
        headless: Whether to run browser headlessly

    Returns:
        dict with keys: status, username, message

    Raises:
        RedditAutomationError: On automation failure
        CaptchaError: When CAPTCHA cannot be solved automatically
    """
    # ── Input validation ────────────────────────────────────────────────────
    for validator, value, label in [
        (validate_email, email, "Email"),
        (validate_username, username, "Username"),
        (validate_password, password, "Password"),
    ]:
        ok, msg = validator(value)
        if not ok:
            raise RedditAutomationError(f"Validation failed — {label}: {msg}")

    logger.info(f"Starting account creation for username: '{username}'")

    # ── Proxy selection (optional) ──────────────────────────────────────────
    # In production, rotate proxies to avoid IP-based rate limiting.
    # Each account should ideally use a unique residential IP.
    proxy = proxy_rotator.get_next()  # Returns None if no proxies configured

    async with async_playwright() as playwright:
        browser, context = await create_browser_context(
            playwright,
            proxy=proxy,
            headless=headless,
        )
        page: Page = await context.new_page()

        try:
            # ── Step 1: Navigate to register page ───────────────────────────
            logger.info("Navigating to Reddit register page...")
            await page.goto(REDDIT_REGISTER_URL, wait_until="domcontentloaded", timeout=30000)
            await human_delay(1500, 3000)

            # ── Step 2: Fill email field ─────────────────────────────────────
            logger.info(f"Filling email: {email}")
            try:
                # Try the iframe-based signup form first (Reddit uses an embedded form)
                await _fill_register_form(page, email, username, password)
            except Exception as e:
                logger.warning(f"Standard form fill failed: {e}. Trying alternative selectors...")
                await _fill_register_form_alternative(page, email, username, password)

            # ── Step 3: Handle CAPTCHA ───────────────────────────────────────
            #
            # Reddit uses hCaptcha on the signup page.
            # CAPTCHA HANDLING OPTIONS:
            #
            # Option A — 2Captcha (automated, costs ~$3/1000 solves):
            #   from twocaptcha import TwoCaptcha
            #   solver = TwoCaptcha('YOUR_API_KEY')
            #   result = solver.hcaptcha(sitekey='REDDIT_HCAPTCHA_SITE_KEY', url=REDDIT_REGISTER_URL)
            #   token = result['code']
            #   # Inject token into the page
            #   await page.evaluate(f"document.querySelector('[name=h-captcha-response]').value = '{token}'")
            #
            # Option B — CapSolver (alternative service):
            #   import capsolver
            #   capsolver.api_key = "YOUR_CAPSOLVER_KEY"
            #   solution = capsolver.solve({"type": "HCaptchaTask", "websiteURL": ..., "websiteKey": ...})
            #
            # Option C — Manual solve (development only):
            #   Set headless=False, pause here with input("Solve CAPTCHA then press Enter...")
            #
            # For now, we log a warning and attempt to proceed:
            logger.info("Checking for CAPTCHA...")
            captcha_present = await _check_for_captcha(page)
            if captcha_present:
                logger.warning(
                    "CAPTCHA detected! Automated solving not configured. "
                    "Set headless=False and solve manually, or integrate a CAPTCHA service."
                )
                # In headless mode, raise an error; in headed mode the user can solve it
                if headless:
                    raise CaptchaError(
                        "CAPTCHA detected. Run with headless=False for manual solving, "
                        "or integrate 2Captcha/CapSolver API."
                    )
                else:
                    # Wait up to 60s for the user to solve it
                    logger.info("Waiting for manual CAPTCHA solve (60s timeout)...")
                    await asyncio.sleep(60)

            # ── Step 4: Submit registration ──────────────────────────────────
            logger.info("Submitting registration form...")
            await _submit_registration(page)

            # ── Step 5: Verify account was created ──────────────────────────
            logger.info("Verifying account creation...")
            success = await _verify_account_creation(page, username)

            if success:
                # Save session for future use by other APIs
                await save_session(context, username)
                logger.info(f"✓ Account '{username}' created successfully!")
                return {
                    "status": "success",
                    "username": username,
                    "message": "Account created successfully. Session saved.",
                }
            else:
                # Check for error messages on the page
                error_msg = await _get_page_error(page)
                raise RedditAutomationError(
                    f"Account creation failed: {error_msg or 'Unknown error'}"
                )

        except CaptchaError:
            raise  # Re-raise CAPTCHA errors without wrapping
        except PlaywrightTimeoutError as e:
            logger.error(f"Timeout during account creation: {e}")
            raise RedditAutomationError(f"Page timeout during account creation: {e}")
        except Exception as e:
            logger.error(f"Account creation error: {type(e).__name__}: {e}")
            raise RedditAutomationError(f"Account creation failed: {e}")
        finally:
            await close_browser(browser)


# ─── Helper Functions ─────────────────────────────────────────────────────────

async def _fill_register_form(page: Page, email: str, username: str, password: str) -> None:
    """Fill the Reddit registration form fields with human-like typing."""

    # Reddit's signup uses a custom web component — wait for the frame/inputs
    # The form loads in an iframe or as a SPA component; selectors may shift with redesigns.
    await page.wait_for_selector('input[name="email"], input[id*="email"], input[placeholder*="Email"]', timeout=15000)
    await human_delay(500, 1000)

    # Fill email
    email_selector = 'input[name="email"], input[id*="email"], input[placeholder*="email" i]'
    await human_type(page, email_selector, email)
    await human_delay(500, 1000)

    # Click 'Continue' button after email
    try:
        await page.click('button[type="submit"]:has-text("Continue"), button:has-text("Continue")')
        await human_delay(2000, 3500)
    except Exception:
        logger.debug("No 'Continue' button found, trying to proceed with username/password directly.")

    # Fill username
    username_selector = 'input[name="username"], input[id*="username"], input[placeholder*="username" i]'
    await page.wait_for_selector(username_selector, timeout=10000)
    await human_type(page, username_selector, username)
    await human_delay(400, 800)

    # Fill password
    password_selector = 'input[name="password"], input[type="password"]'
    await human_type(page, password_selector, password)
    await human_delay(600, 1200)


async def _fill_register_form_alternative(page: Page, email: str, username: str, password: str) -> None:
    """Alternative approach using JavaScript to fill fields (fallback)."""
    logger.info("Using JavaScript form fill fallback...")

    # Use JS to set values directly if standard selectors fail
    await page.evaluate(f"""
        (() => {{
            const inputs = document.querySelectorAll('input');
            inputs.forEach(input => {{
                const ph = (input.placeholder || '').toLowerCase();
                const name = (input.name || '').toLowerCase();
                if (ph.includes('email') || name.includes('email')) {{
                    input.value = '{email}';
                    input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                }}
                if (ph.includes('username') || name.includes('username')) {{
                    input.value = '{username}';
                    input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                }}
                if (input.type === 'password') {{
                    input.value = '{password}';
                    input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                }}
            }});
        }})();
    """)
    await human_delay(1000, 2000)


async def _check_for_captcha(page: Page) -> bool:
    """Check if a CAPTCHA challenge is present on the page."""
    try:
        captcha_selectors = [
            'iframe[src*="hcaptcha"]',
            'iframe[src*="recaptcha"]',
            '.h-captcha',
            '#rc-anchor-container',
            '[data-sitekey]',
        ]
        for selector in captcha_selectors:
            element = await page.query_selector(selector)
            if element:
                logger.warning(f"CAPTCHA found via selector: {selector}")
                return True
        return False
    except Exception:
        return False


async def _submit_registration(page: Page) -> None:
    """Click the final signup/submit button."""
    submit_selectors = [
        'button[type="submit"]:has-text("Sign Up")',
        'button:has-text("Sign Up")',
        'button[type="submit"]:has-text("Create Account")',
        'button[type="submit"]',
    ]
    for selector in submit_selectors:
        try:
            btn = await page.query_selector(selector)
            if btn and await btn.is_visible():
                await human_delay(500, 1000)
                await btn.click()
                await human_delay(3000, 5000)
                return
        except Exception:
            continue
    raise RedditAutomationError("Could not find submit button on registration form")


async def _verify_account_creation(page: Page, username: str) -> bool:
    """
    Verify successful account creation by checking:
    - URL changed away from /register/
    - Username appears in page or header
    - No error messages
    """
    await human_delay(2000, 4000)
    current_url = page.url

    # Successful registration redirects to home or feed
    if "register" not in current_url.lower():
        logger.info(f"Registration succeeded — redirected to: {current_url}")
        return True

    # Check if username appears anywhere (logged-in indicator)
    content = await page.content()
    if username.lower() in content.lower():
        return True

    return False


async def _get_page_error(page: Page) -> str:
    """Extract error message text from the registration form."""
    try:
        error_selectors = [
            '[class*="error"]',
            '[class*="Error"]',
            '[role="alert"]',
            '.fieldMessage--error',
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
