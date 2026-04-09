"""
browser.py — Browser Utility Module
====================================
Handles Playwright browser initialization with:
  - Random user-agent rotation (anti-detection)
  - Stealth settings to avoid bot fingerprinting
  - Optional proxy support
  - Human-like delays and typing simulation
  - Session persistence via browser storage state
"""

import asyncio
import random
import logging
from pathlib import Path
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

logger = logging.getLogger("reddit_automation.browser")

# ─── User Agent Pool ──────────────────────────────────────────────────────────
# Rotate between realistic desktop user agents to avoid fingerprinting.
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_3_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

# Sessions directory — stores browser cookies/localStorage per username
SESSIONS_DIR = Path("sessions")
SESSIONS_DIR.mkdir(exist_ok=True)


def get_random_user_agent() -> str:
    """Pick a random user agent from the pool."""
    return random.choice(USER_AGENTS)


def get_session_path(username: str) -> Path:
    """Return the storage-state JSON path for a given user."""
    return SESSIONS_DIR / f"{username}.json"


async def human_delay(min_ms: int = 300, max_ms: int = 1200) -> None:
    """
    Simulate human reaction time with a random delay.
    Anti-detection: real users don't click instantly after page load.
    """
    delay = random.randint(min_ms, max_ms) / 1000
    await asyncio.sleep(delay)


async def human_type(page: Page, selector: str, text: str) -> None:
    """
    Type text character-by-character with random delays.
    Anti-detection: mimics realistic typing speed variations.
    """
    await page.click(selector)
    await human_delay(200, 500)
    for char in text:
        await page.keyboard.type(char)
        # Random delay between 50ms and 200ms per keystroke
        await asyncio.sleep(random.uniform(0.05, 0.20))


async def create_browser_context(
    playwright,
    proxy: dict = None,
    storage_state_path: str = None,
    headless: bool = True,
) -> tuple[Browser, BrowserContext]:
    """
    Launch Chromium with stealth settings and return (browser, context).

    Args:
        playwright: Playwright instance
        proxy: Optional dict with keys 'server', 'username', 'password'
                Example: {"server": "http://proxy_ip:port", "username": "u", "password": "p"}
        storage_state_path: Path to saved session JSON (cookies + localStorage)
        headless: Run browser headlessly (True for production, False for debugging)

    Anti-detection techniques applied:
        - Custom user agent
        - Disabled webdriver flag
        - Realistic viewport size
        - No automation extensions
    """
    user_agent = get_random_user_agent()
    viewport = random.choice([
        {"width": 1920, "height": 1080},
        {"width": 1366, "height": 768},
        {"width": 1536, "height": 864},
        {"width": 1440, "height": 900},
    ])

    launch_args = {
        "headless": headless,
        "args": [
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-blink-features=AutomationControlled",  # Hide Selenium/Playwright flag
            "--disable-dev-shm-usage",
            "--disable-infobars",
            "--disable-extensions",
            "--disable-gpu",
            "--window-size=1920,1080",
        ],
    }

    if proxy:
        launch_args["proxy"] = {
            "server": proxy.get("server"),
            "username": proxy.get("username"),
            "password": proxy.get("password"),
        }

    browser: Browser = await playwright.chromium.launch(**launch_args)

    context_args = {
        "user_agent": user_agent,
        "viewport": viewport,
        "locale": "en-US",
        "timezone_id": "America/New_York",
        # Realistic permissions
        "permissions": ["geolocation"],
        # Override JS properties to hide automation
        "java_script_enabled": True,
        "extra_http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
        },
    }

    if storage_state_path and Path(storage_state_path).exists():
        context_args["storage_state"] = storage_state_path
        logger.info(f"Loaded session from {storage_state_path}")

    context: BrowserContext = await browser.new_context(**context_args)

    # Inject JS to mask automation properties (navigator.webdriver = false)
    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.chrome = { runtime: {} };
    """)

    logger.info(f"Browser context created | UA: {user_agent[:60]}...")
    return browser, context


async def save_session(context: BrowserContext, username: str) -> str:
    """Save browser cookies and storage state for session reuse."""
    path = str(get_session_path(username))
    await context.storage_state(path=path)
    logger.info(f"Session saved for user '{username}' → {path}")
    return path


async def close_browser(browser: Browser) -> None:
    """Gracefully close the browser."""
    await browser.close()
    logger.info("Browser closed.")
