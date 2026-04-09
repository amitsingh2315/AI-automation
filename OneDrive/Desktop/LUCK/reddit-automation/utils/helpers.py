"""
helpers.py — General Utility Helpers
======================================
Provides:
  - Retry decorator with exponential backoff
  - Structured JSON logging setup
  - Proxy rotation support
  - Input validation helpers
  - Error categorization
"""

import asyncio
import functools
import logging
import logging.config
import random
import time
from typing import Any, Callable, List, Optional


# ─── Logging Configuration ────────────────────────────────────────────────────

def setup_logging(level: str = "INFO") -> None:
    """
    Configure structured logging to both console and file.
    All modules use the 'reddit_automation' logger hierarchy.
    """
    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "detailed": {
                "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
            "simple": {
                "format": "%(levelname)s | %(message)s",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "detailed",
                "level": level,
            },
            "file": {
                "class": "logging.FileHandler",
                "filename": "reddit_automation.log",
                "formatter": "detailed",
                "level": "DEBUG",
                "encoding": "utf-8",
            },
        },
        "root": {
            "level": "DEBUG",
            "handlers": ["console", "file"],
        },
    })


logger = logging.getLogger("reddit_automation.helpers")


# ─── Retry Mechanism ──────────────────────────────────────────────────────────

def retry_async(
    max_attempts: int = 3,
    delay_seconds: float = 2.0,
    backoff_multiplier: float = 2.0,
    exceptions: tuple = (Exception,),
):
    """
    Async retry decorator with exponential backoff.

    Usage:
        @retry_async(max_attempts=3, delay_seconds=1.0)
        async def my_function():
            ...

    Args:
        max_attempts: Maximum number of retry attempts
        delay_seconds: Initial delay between retries (doubles each time)
        backoff_multiplier: Factor to multiply delay by on each retry
        exceptions: Tuple of exception types to catch and retry on
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            current_delay = delay_seconds

            for attempt in range(1, max_attempts + 1):
                try:
                    result = await func(*args, **kwargs)
                    if attempt > 1:
                        logger.info(f"'{func.__name__}' succeeded on attempt {attempt}")
                    return result
                except exceptions as e:
                    last_exception = e
                    if attempt < max_attempts:
                        # Add small random jitter to avoid thundering herd
                        jitter = random.uniform(0, current_delay * 0.2)
                        wait_time = current_delay + jitter
                        logger.warning(
                            f"'{func.__name__}' attempt {attempt}/{max_attempts} failed: "
                            f"{type(e).__name__}: {e}. Retrying in {wait_time:.1f}s..."
                        )
                        await asyncio.sleep(wait_time)
                        current_delay *= backoff_multiplier
                    else:
                        logger.error(
                            f"'{func.__name__}' failed after {max_attempts} attempts: "
                            f"{type(e).__name__}: {e}"
                        )

            raise last_exception  # Re-raise the last exception after all attempts

        return wrapper
    return decorator


# ─── Proxy Rotation ───────────────────────────────────────────────────────────

class ProxyRotator:
    """
    Simple round-robin proxy rotator.

    Usage:
        rotator = ProxyRotator([
            {"server": "http://proxy1:8080", "username": "u", "password": "p"},
            {"server": "http://proxy2:8080", "username": "u", "password": "p"},
        ])
        proxy = rotator.get_next()

    In production, integrate with services like:
        - BrightData / Luminati
        - Oxylabs
        - SmartProxy
        - ProxyMesh
    """

    def __init__(self, proxy_list: List[dict] = None):
        self._proxies = proxy_list or []
        self._index = 0

    def add_proxy(self, proxy: dict) -> None:
        """Add a proxy dict with keys: server, username, password."""
        self._proxies.append(proxy)

    def get_next(self) -> Optional[dict]:
        """Return the next proxy in round-robin order. Returns None if no proxies configured."""
        if not self._proxies:
            return None
        proxy = self._proxies[self._index % len(self._proxies)]
        self._index += 1
        logger.debug(f"Using proxy: {proxy.get('server', 'unknown')}")
        return proxy

    def get_random(self) -> Optional[dict]:
        """Return a random proxy from the pool."""
        if not self._proxies:
            return None
        return random.choice(self._proxies)

    @property
    def count(self) -> int:
        return len(self._proxies)


# Singleton proxy rotator — configure from environment or config file
proxy_rotator = ProxyRotator()


# ─── Input Validation ─────────────────────────────────────────────────────────

def validate_username(username: str) -> tuple[bool, str]:
    """
    Validate Reddit username format.
    Rules: 3-20 chars, alphanumeric + underscores, no leading/trailing underscores.
    """
    import re
    if not username:
        return False, "Username cannot be empty"
    if len(username) < 3 or len(username) > 20:
        return False, f"Username must be 3-20 characters (got {len(username)})"
    if not re.match(r'^[A-Za-z0-9_]+$', username):
        return False, "Username can only contain letters, numbers, and underscores"
    if username.startswith('_') or username.endswith('_'):
        return False, "Username cannot start or end with underscore"
    return True, "Valid"


def validate_password(password: str) -> tuple[bool, str]:
    """Validate Reddit password minimum requirements."""
    if not password:
        return False, "Password cannot be empty"
    if len(password) < 8:
        return False, "Password must be at least 8 characters"
    return True, "Valid"


def validate_email(email: str) -> tuple[bool, str]:
    """Basic email format validation."""
    import re
    if not email:
        return False, "Email cannot be empty"
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if not re.match(pattern, email):
        return False, f"Invalid email format: {email}"
    return True, "Valid"


def validate_subreddit_name(subreddit: str) -> tuple[bool, str]:
    """Validate subreddit name format (letters, numbers, underscores, 3-21 chars)."""
    import re
    subreddit = subreddit.lstrip('r/')
    if not subreddit:
        return False, "Subreddit name cannot be empty"
    if len(subreddit) < 2 or len(subreddit) > 21:
        return False, f"Subreddit name must be 2-21 characters (got {len(subreddit)})"
    if not re.match(r'^[A-Za-z0-9_]+$', subreddit):
        return False, "Subreddit name can only contain letters, numbers, and underscores"
    return True, "Valid"


def validate_post_content(title: str, content: str) -> tuple[bool, str]:
    """Validate post title and content are not empty and within limits."""
    if not title or not title.strip():
        return False, "Post title cannot be empty"
    if len(title.strip()) > 300:
        return False, f"Post title too long ({len(title)} chars, max 300)"
    if not content or not content.strip():
        return False, "Post content cannot be empty"
    return True, "Valid"


# ─── Error Helpers ────────────────────────────────────────────────────────────

class RedditAutomationError(Exception):
    """Base exception for all Reddit automation errors."""
    pass


class LoginError(RedditAutomationError):
    """Raised when Reddit login fails."""
    pass


class CaptchaError(RedditAutomationError):
    """
    Raised when CAPTCHA is encountered.

    CAPTCHA Handling Options:
    ──────────────────────────
    1. 2Captcha Integration (recommended for production):
       - Sign up at https://2captcha.com and get an API key
       - Use the '2captcha-python' library: pip install 2captcha-python
       - Solve reCaptcha v2/v3 by sending site key + page URL to the API
       - 2Captcha workers solve it in ~30 seconds, return a token
       - Inject token into the page: page.evaluate(f"document.getElementById('g-recaptcha-response').innerHTML = '{token}'")

    2. Anti-Captcha (alternative service):
       - Similar to 2Captcha but often faster
       - https://anti-captcha.com

    3. Manual Solve (for development):
       - Run browser in headful mode (headless=False)
       - Pause automation when CAPTCHA appears
       - Let the developer solve it manually, then resume

    4. hCaptcha Bypass (Reddit uses hCaptcha):
       - Use 'capsolver' Python library
       - pip install capsolver
    """
    pass


class SubredditError(RedditAutomationError):
    """Raised for subreddit-related errors (private, banned, not found)."""
    pass


class PostError(RedditAutomationError):
    """Raised when post creation fails."""
    pass


class SessionError(RedditAutomationError):
    """Raised when session/cookie is invalid or expired."""
    pass


def format_error_response(error: Exception, context: str = "") -> dict:
    """Format a consistent error response dict for API endpoints."""
    error_type = type(error).__name__
    return {
        "status": "error",
        "error_type": error_type,
        "message": str(error),
        "context": context,
    }
