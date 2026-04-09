"""
main.py — Reddit Automation API
=================================
FastAPI application exposing three REST endpoints:

  POST /create-account   — Create a new Reddit account
  POST /join-subreddit   — Join a subreddit as an existing user
  POST /create-post      — Create a text post in a subreddit

Run locally:
  uvicorn main:app --host 0.0.0.0 --port 8000 --reload

Swagger UI:
  http://localhost:8000/docs

API Redoc:
  http://localhost:8000/redoc
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from pydantic import BaseModel, EmailStr, Field
from pathlib import Path

from automation.reddit_account import create_reddit_account
from automation.join_subreddit import join_subreddit
from automation.create_post import create_reddit_post
from utils.helpers import (
    setup_logging,
    format_error_response,
    CaptchaError,
    LoginError,
    SessionError,
    SubredditError,
    PostError,
    RedditAutomationError,
)

# ─── Logging Setup ────────────────────────────────────────────────────────────
setup_logging(level="INFO")
logger = logging.getLogger("reddit_automation.api")


# ─── App Lifespan ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info("━━━ Reddit Automation API Starting up ━━━")
    yield
    logger.info("━━━ Reddit Automation API Shutting down ━━━")


# ─── FastAPI App ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Reddit Automation API",
    description="""
A production-ready Reddit automation backend built with FastAPI + Playwright.

## Features
- 🚀 **Create Reddit Accounts** — Automated signup with anti-detection
- 🔗 **Join Subreddits** — Join communities using saved sessions
- 📝 **Create Posts** — Submit text posts to subreddits

## Anti-Detection Mechanisms
- Random user-agent rotation
- Human-like typing simulation with random delays
- Browser fingerprint masking (navigator.webdriver = undefined)
- Optional proxy support with rotation

## Notes
- Accounts are created via browser automation (Playwright Chromium)
- Sessions are persisted locally in the `sessions/` directory
- CAPTCHA handling requires external service (2Captcha/CapSolver) for production use
""",
    version="1.0.0",
    contact={"name": "Reddit Automation Bot", "email": "admin@example.com"},
    license_info={"name": "MIT"},
    lifespan=lifespan,
)

# ─── CORS Middleware ──────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production to your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Global Exception Handler ──────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler to return consistent JSON error responses."""
    logger.error(f"Unhandled exception on {request.url}: {type(exc).__name__}: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
        },
    )


# ─── Request / Response Models ────────────────────────────────────────────────

class CreateAccountRequest(BaseModel):
    """Request body for creating a Reddit account."""
    username: str = Field(
        ...,
        min_length=3,
        max_length=20,
        description="Desired Reddit username (3-20 chars, alphanumeric + underscores)",
        example="cool_user_42",
    )
    password: str = Field(
        ...,
        min_length=8,
        description="Account password (minimum 8 characters)",
        example="SecurePass123!",
    )
    email: EmailStr = Field(
        ...,
        description="Valid email address for the account",
        example="user@example.com",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "username": "cool_user_42",
                "password": "SecurePass123!",
                "email": "user@example.com",
            }
        }


class CreateAccountResponse(BaseModel):
    status: str = Field(..., example="success")
    username: str = Field(..., example="cool_user_42")
    message: str = Field(..., example="Account created successfully. Session saved.")


class JoinSubredditRequest(BaseModel):
    """Request body for joining a subreddit."""
    username: str = Field(
        ...,
        min_length=3,
        max_length=20,
        description="Reddit username (must have a saved session)",
        example="cool_user_42",
    )
    subreddit: str = Field(
        ...,
        min_length=2,
        max_length=21,
        description="Name of the subreddit to join (without 'r/' prefix)",
        example="startups",
    )
    password: str = Field(
        None,
        description="Password (optional, used to refresh expired sessions)",
        example="SecurePass123!",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "username": "cool_user_42",
                "subreddit": "startups",
                "password": None,
            }
        }


class JoinSubredditResponse(BaseModel):
    subreddit: str = Field(..., example="startups")
    joined: bool = Field(..., example=True)
    status: str = Field(..., example="success")
    message: str = Field(..., example="Successfully joined r/startups")


class CreatePostRequest(BaseModel):
    """Request body for creating a Reddit post."""
    username: str = Field(
        ...,
        min_length=3,
        max_length=20,
        description="Reddit username (must have a saved session)",
        example="cool_user_42",
    )
    subreddit: str = Field(
        ...,
        min_length=2,
        max_length=21,
        description="Target subreddit name (without 'r/' prefix)",
        example="startups",
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="Post title (1-300 characters)",
        example="My first automated post",
    )
    content: str = Field(
        ...,
        min_length=1,
        description="Post body text content",
        example="This post was created using an automation bot.",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "username": "cool_user_42",
                "subreddit": "startups",
                "title": "My first automated post",
                "content": "This post was created using an automation bot.",
            }
        }


class CreatePostResponse(BaseModel):
    status: str = Field(..., example="posted")
    post_url: str = Field(..., example="https://reddit.com/r/startups/comments/abc123/my_first_post/")
    subreddit: str = Field(..., example="startups")
    title: str = Field(..., example="My first automated post")


class HealthResponse(BaseModel):
    status: str = Field(..., example="healthy")
    version: str = Field(..., example="1.0.0")
    service: str = Field(..., example="Reddit Automation API")


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get(
    "/",
    summary="Root endpoint",
    tags=["Health"],
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def root():
    """Landing page — returns a beautiful HTML dashboard."""
    html = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Reddit Automation API</title>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    :root {
      --bg: #0d0d12;
      --surface: #16161e;
      --surface2: #1e1e2a;
      --border: rgba(255,255,255,0.07);
      --accent: #ff4500;
      --accent2: #ff6534;
      --green: #22c55e;
      --blue: #3b82f6;
      --purple: #a855f7;
      --orange: #f97316;
      --text: #e2e2e8;
      --muted: #6b7280;
    }

    body {
      font-family: 'Inter', sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 48px 16px 80px;
    }

    /* ── Hero ── */
    .hero {
      text-align: center;
      margin-bottom: 56px;
    }
    .logo {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 72px; height: 72px;
      border-radius: 20px;
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      font-size: 36px;
      margin-bottom: 24px;
      box-shadow: 0 0 40px rgba(255,69,0,0.35);
      animation: pulse 3s ease-in-out infinite;
    }
    @keyframes pulse {
      0%,100% { box-shadow: 0 0 30px rgba(255,69,0,0.3); }
      50%      { box-shadow: 0 0 60px rgba(255,69,0,0.55); }
    }
    .hero h1 {
      font-size: clamp(28px, 5vw, 48px);
      font-weight: 800;
      letter-spacing: -1px;
      background: linear-gradient(135deg, #fff 30%, var(--accent2));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    .hero p {
      margin-top: 12px;
      color: var(--muted);
      font-size: 16px;
      max-width: 520px;
      line-height: 1.6;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      margin-top: 20px;
      padding: 6px 14px;
      border-radius: 999px;
      background: rgba(34,197,94,0.12);
      border: 1px solid rgba(34,197,94,0.3);
      color: var(--green);
      font-size: 13px;
      font-weight: 600;
    }
    .badge-dot {
      width: 8px; height: 8px;
      border-radius: 50%;
      background: var(--green);
      animation: blink 1.5s ease-in-out infinite;
    }
    @keyframes blink {
      0%,100% { opacity: 1; }
      50%      { opacity: 0.3; }
    }

    /* ── Stats ── */
    .stats {
      display: flex;
      gap: 16px;
      flex-wrap: wrap;
      justify-content: center;
      margin-bottom: 48px;
      width: 100%;
      max-width: 860px;
    }
    .stat-card {
      flex: 1;
      min-width: 180px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px;
      text-align: center;
      transition: transform 0.2s, border-color 0.2s;
    }
    .stat-card:hover {
      transform: translateY(-3px);
      border-color: rgba(255,255,255,0.15);
    }
    .stat-icon { font-size: 28px; margin-bottom: 10px; }
    .stat-value {
      font-size: 28px;
      font-weight: 700;
      letter-spacing: -0.5px;
    }
    .stat-label { font-size: 13px; color: var(--muted); margin-top: 4px; }

    /* ── Endpoints ── */
    .section-title {
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 2px;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 20px;
      text-align: center;
    }
    .endpoints {
      display: flex;
      flex-direction: column;
      gap: 12px;
      width: 100%;
      max-width: 860px;
      margin-bottom: 48px;
    }
    .endpoint {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 20px 24px;
      display: flex;
      align-items: center;
      gap: 16px;
      transition: transform 0.2s, border-color 0.2s;
    }
    .endpoint:hover {
      transform: translateX(4px);
      border-color: rgba(255,255,255,0.14);
    }
    .method {
      font-size: 11px;
      font-weight: 700;
      padding: 4px 10px;
      border-radius: 6px;
      min-width: 52px;
      text-align: center;
      letter-spacing: 0.5px;
    }
    .method.get  { background: rgba(59,130,246,0.15); color: var(--blue); border: 1px solid rgba(59,130,246,0.3); }
    .method.post { background: rgba(34,197,94,0.12);  color: var(--green); border: 1px solid rgba(34,197,94,0.3); }
    .ep-path {
      font-family: 'Courier New', monospace;
      font-size: 15px;
      font-weight: 600;
      color: #fff;
    }
    .ep-desc { font-size: 13px; color: var(--muted); margin-left: auto; }

    /* ── CTA ── */
    .cta {
      display: flex;
      gap: 16px;
      flex-wrap: wrap;
      justify-content: center;
      margin-bottom: 64px;
    }
    .btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 14px 28px;
      border-radius: 12px;
      font-size: 15px;
      font-weight: 600;
      text-decoration: none;
      transition: transform 0.2s, opacity 0.2s;
    }
    .btn:hover { transform: translateY(-2px); opacity: 0.9; }
    .btn-primary {
      background: linear-gradient(135deg, var(--accent), var(--accent2));
      color: #fff;
      box-shadow: 0 4px 24px rgba(255,69,0,0.35);
    }
    .btn-secondary {
      background: var(--surface2);
      color: var(--text);
      border: 1px solid var(--border);
    }

    /* ── Footer ── */
    footer {
      color: var(--muted);
      font-size: 13px;
      text-align: center;
    }
    footer a { color: var(--accent); text-decoration: none; }
    footer a:hover { text-decoration: underline; }
  </style>
</head>
<body>

  <div class="hero">
    <div class="logo">🤖</div>
    <h1>Reddit Automation API</h1>
    <p>A production-ready automation backend built with FastAPI &amp; Playwright for Reddit account management, subreddit joining, and post creation.</p>
    <div class="badge"><span class="badge-dot"></span> Service Online &mdash; v1.0.0</div>
  </div>

  <div class="stats">
    <div class="stat-card">
      <div class="stat-icon">🚀</div>
      <div class="stat-value" style="color:var(--accent)">3</div>
      <div class="stat-label">Automation Endpoints</div>
    </div>
    <div class="stat-card">
      <div class="stat-icon">🛡️</div>
      <div class="stat-value" style="color:var(--blue)">5+</div>
      <div class="stat-label">Anti-Detection Layers</div>
    </div>
    <div class="stat-card">
      <div class="stat-icon">⚡</div>
      <div class="stat-value" style="color:var(--green)">Live</div>
      <div class="stat-label">API Status</div>
    </div>
    <div class="stat-card">
      <div class="stat-icon">🎭</div>
      <div class="stat-value" style="color:var(--purple)">PW</div>
      <div class="stat-label">Playwright Powered</div>
    </div>
  </div>

  <p class="section-title">Available Endpoints</p>
  <div class="endpoints">
    <div class="endpoint">
      <span class="method get">GET</span>
      <span class="ep-path">/health</span>
      <span class="ep-desc">Service health check</span>
    </div>
    <div class="endpoint">
      <span class="method post">POST</span>
      <span class="ep-path">/create-account</span>
      <span class="ep-desc">Automate Reddit signup</span>
    </div>
    <div class="endpoint">
      <span class="method post">POST</span>
      <span class="ep-path">/join-subreddit</span>
      <span class="ep-desc">Join a subreddit via saved session</span>
    </div>
    <div class="endpoint">
      <span class="method post">POST</span>
      <span class="ep-path">/create-post</span>
      <span class="ep-desc">Submit a text post to a subreddit</span>
    </div>
  </div>

  <div class="cta">
    <a href="/docs" class="btn btn-primary">📖 Swagger UI</a>
    <a href="/redoc" class="btn btn-secondary">📄 ReDoc Docs</a>
    <a href="/health" class="btn btn-secondary">💚 Health Check</a>
  </div>

  <footer>
    Built with ❤️ using <a href="https://fastapi.tiangolo.com" target="_blank">FastAPI</a> &amp; <a href="https://playwright.dev" target="_blank">Playwright</a> &mdash; Ready to deploy on <a href="https://render.com" target="_blank">Render</a>
  </footer>

</body>
</html>
"""
    return HTMLResponse(content=html)


@app.get(
    "/health",
    summary="Health Check",
    tags=["Health"],
    response_model=HealthResponse,
)
async def health_check():
    """Returns service health status. Used by hosting platforms (Render, Railway) for uptime checks."""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        service="Reddit Automation API",
    )


@app.get(
    "/sessions",
    summary="List Active Sessions",
    tags=["Health"],
)
async def list_sessions():
    """
    Returns a list of usernames that have saved browser sessions on disk.

    Useful for checking which accounts are ready to use with
    `/join-subreddit` or `/create-post` without needing to re-authenticate.
    """
    sessions_dir = Path("sessions")
    if not sessions_dir.exists():
        return {"sessions": [], "count": 0}
    sessions = sorted([f.stem for f in sessions_dir.glob("*.json")])
    logger.info(f"Sessions listed: {sessions}")
    return {"sessions": sessions, "count": len(sessions)}


@app.post(
    "/create-account",
    summary="Create Reddit Account",
    tags=["Account"],
    response_model=CreateAccountResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"description": "Account created successfully"},
        400: {"description": "Validation error (invalid username/password/email format)"},
        422: {"description": "CAPTCHA detected — automated solving not available"},
        500: {"description": "Internal automation error"},
    },
)
async def api_create_account(request: CreateAccountRequest):
    """
    ## Create a New Reddit Account

    Automates the Reddit signup process using Playwright browser automation.

    ### Process:
    1. Opens Reddit registration page in a headless Chromium browser
    2. Fills in email, username, and password with human-like typing
    3. Handles CAPTCHA (requires 2Captcha/CapSolver integration for production)
    4. Submits the form and verifies account creation
    5. Saves the browser session (cookies) for future API calls

    ### Anti-Detection Features:
    - Random user-agent from a curated pool
    - Keystroke delays mimicking human typing speed (50-200ms per character)
    - Browser automation flags masked (navigator.webdriver = undefined)
    - Random delays between actions (300ms-3s)

    ### CAPTCHA Note:
    Reddit uses hCaptcha. For production use, integrate:
    - **2Captcha**: ~$3/1000 solves — https://2captcha.com
    - **CapSolver**: Alternative service — https://capsolver.com

    ### Session:
    Sessions are saved to `sessions/{username}.json` for use by other endpoints.
    """
    logger.info(f"API: /create-account called for '{request.username}'")

    try:
        result = await create_reddit_account(
            username=request.username,
            password=request.password,
            email=request.email,
            headless=True,
        )
        logger.info(f"API: /create-account success for '{request.username}'")
        return CreateAccountResponse(**result)

    except CaptchaError as e:
        logger.warning(f"CAPTCHA error for '{request.username}': {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "status": "error",
                "error_type": "CaptchaError",
                "message": str(e),
                "resolution": "Integrate 2Captcha or CapSolver API, or run with headless=False for manual solving",
            },
        )

    except RedditAutomationError as e:
        logger.error(f"Automation error for '{request.username}': {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=format_error_response(e, context=f"create-account for {request.username}"),
        )

    except Exception as e:
        logger.error(f"Unexpected error in /create-account: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=format_error_response(e, context="create-account"),
        )


@app.post(
    "/join-subreddit",
    summary="Join a Subreddit",
    tags=["Subreddit"],
    response_model=JoinSubredditResponse,
    responses={
        200: {"description": "Successfully joined subreddit"},
        400: {"description": "Invalid input or subreddit cannot be joined"},
        401: {"description": "No valid session — create account first"},
        404: {"description": "Subreddit not found"},
        500: {"description": "Internal automation error"},
    },
)
async def api_join_subreddit(request: JoinSubredditRequest):
    """
    ## Join a Reddit Subreddit

    Uses the saved browser session to navigate to the subreddit and click Join.

    ### Prerequisites:
    - Must call `/create-account` first to establish a session, OR
    - Provide the `password` field to refresh an expired session

    ### Subreddit Types Handled:
    - **Public** — Joins immediately by clicking the Join button
    - **Restricted** — Sends a "Request to Join" (mod approval needed)
    - **Private** — Returns error (cannot join without invitation)
    - **Quarantined** — Accepts the warning and attempts to join
    - **Banned/Not Found** — Returns descriptive error

    ### Idempotent:
    If already a member, returns `joined: true` without clicking anything.
    """
    logger.info(f"API: /join-subreddit called | user='{request.username}' subreddit='r/{request.subreddit}'")

    try:
        result = await join_subreddit(
            username=request.username,
            subreddit=request.subreddit,
            password=request.password,
            headless=True,
        )
        logger.info(f"API: /join-subreddit success | r/{request.subreddit}")
        return JoinSubredditResponse(**result)

    except SessionError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=format_error_response(e, context="join-subreddit"),
        )

    except SubredditError as e:
        status_code = status.HTTP_404_NOT_FOUND if "not exist" in str(e) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(
            status_code=status_code,
            detail=format_error_response(e, context="join-subreddit"),
        )

    except LoginError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=format_error_response(e, context="join-subreddit"),
        )

    except RedditAutomationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=format_error_response(e, context="join-subreddit"),
        )

    except Exception as e:
        logger.error(f"Unexpected error in /join-subreddit: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=format_error_response(e, context="join-subreddit"),
        )


@app.post(
    "/create-post",
    summary="Create a Reddit Post",
    tags=["Post"],
    response_model=CreatePostResponse,
    responses={
        200: {"description": "Post created successfully"},
        400: {"description": "Validation error or post submission failed"},
        401: {"description": "No valid session — create account first"},
        422: {"description": "Subreddit does not allow posting"},
        500: {"description": "Internal automation error"},
    },
)
async def api_create_post(request: CreatePostRequest):
    """
    ## Create a Reddit Post

    Uses the saved browser session to submit a text post in the specified subreddit.

    ### Prerequisites:
    - Must have joined the target subreddit via `/join-subreddit`
    - Must call `/create-account` first to establish a session

    ### Post Requirements:
    - Title: 1-300 characters (cannot be empty)
    - Content: At least 1 non-whitespace character
    - Subreddit: User must be a member (for restricted/approved-only communities)

    ### Returns:
    The direct URL to the newly created post on Reddit.

    ### Example Post URL:
    `https://www.reddit.com/r/startups/comments/abc123/my_first_automated_post/`
    """
    logger.info(f"API: /create-post called | user='{request.username}' subreddit='r/{request.subreddit}'")

    try:
        result = await create_reddit_post(
            username=request.username,
            subreddit=request.subreddit,
            title=request.title,
            content=request.content,
            headless=True,
        )
        logger.info(f"API: /create-post success | URL: {result.get('post_url', 'N/A')}")
        return CreatePostResponse(**result)

    except SessionError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=format_error_response(e, context="create-post"),
        )

    except SubredditError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=format_error_response(e, context="create-post"),
        )

    except PostError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=format_error_response(e, context="create-post"),
        )

    except RedditAutomationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=format_error_response(e, context="create-post"),
        )

    except Exception as e:
        logger.error(f"Unexpected error in /create-post: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=format_error_response(e, context="create-post"),
        )
