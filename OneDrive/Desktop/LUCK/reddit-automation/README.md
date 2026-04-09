# Reddit Automation API

A **production-ready Reddit automation backend** built with **FastAPI** + **Playwright**.  
Automates Reddit actions (account creation, subreddit joining, post creation) via REST APIs, with full anti-detection built in.

---

## 📦 Project Structure

```
reddit-automation/
│
├── main.py                    # FastAPI app — all 3 REST endpoints
├── automation/
│   ├── reddit_account.py      # Account creation automation
│   ├── join_subreddit.py      # Subreddit join automation
│   └── create_post.py         # Post creation automation
│
├── utils/
│   ├── browser.py             # Playwright browser management + anti-detection
│   └── helpers.py             # Retry logic, logging, validation, proxy rotation
│
├── sessions/                  # Auto-created — stores browser session cookies
├── requirements.txt
├── Dockerfile
├── render.yaml                # Render.com deployment config
└── README.md
```

---

## 🚀 Setup Instructions

### Prerequisites
- Python 3.11+
- pip

### 1. Clone & Install
```bash
git clone https://github.com/YOUR_USERNAME/reddit-automation.git
cd reddit-automation

# Create virtual environment (recommended)
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

# Install Python dependencies
pip install -r requirements.txt
```

### 2. Install Playwright Browsers
```bash
# Install Chromium (required for browser automation)
playwright install chromium
playwright install-deps chromium   # Linux only — installs system deps
```

### 3. Run the Server
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at: **http://localhost:8000**

---

## 📖 API Endpoints

### Interactive Docs (Swagger UI)
```
http://localhost:8000/docs
```

### ReDoc
```
http://localhost:8000/redoc
```

---

## 🔌 API Reference

### POST `/create-account`
Create a new Reddit account via browser automation.

**Request:**
```json
{
  "username": "cool_user_42",
  "password": "SecurePass123!",
  "email": "user@example.com"
}
```

**Response (201):**
```json
{
  "status": "success",
  "username": "cool_user_42",
  "message": "Account created successfully. Session saved."
}
```

> **Note:** Reddit uses hCaptcha. For production, integrate **2Captcha** (`pip install 2captcha-python`) or **CapSolver** (`pip install capsolver`). See `utils/helpers.py` for detailed instructions.

---

### POST `/join-subreddit`
Join a subreddit using a saved session.

**Request:**
```json
{
  "username": "cool_user_42",
  "subreddit": "startups",
  "password": null
}
```

**Response (200):**
```json
{
  "subreddit": "startups",
  "joined": true,
  "status": "success",
  "message": "Successfully joined r/startups"
}
```

> **Note:** The session for `username` must exist (created via `/create-account`).  
> Pass `password` to auto-refresh an expired session.

---

### POST `/create-post`
Submit a text post to a subreddit.

**Request:**
```json
{
  "username": "cool_user_42",
  "subreddit": "startups",
  "title": "My first automated post",
  "content": "This post was created using an automation bot."
}
```

**Response (200):**
```json
{
  "status": "posted",
  "post_url": "https://reddit.com/r/startups/comments/abc123/my_first_automated_post/",
  "subreddit": "startups",
  "title": "My first automated post"
}
```

---

## 🛡️ Anti-Detection Mechanisms

| Mechanism | Description |
|---|---|
| **Random User-Agent** | Rotates between 6 realistic desktop browsers |
| **Human Typing Simulation** | 50–200ms delay per keystroke, space characters slower |
| **Random Action Delays** | 300ms–3s random sleep between page interactions |
| **Webdriver Masking** | `navigator.webdriver = undefined` via JS injection |
| **Realistic Viewport** | Randomized from common desktop resolutions |
| **Locale & Timezone** | Set to `en-US` / `America/New_York` |
| **Proxy Support** | Configurable proxy rotation via `ProxyRotator` in `helpers.py` |

### Configuring Proxies
```python
# In utils/helpers.py or your startup code:
from utils.helpers import proxy_rotator

proxy_rotator.add_proxy({
    "server": "http://your-proxy-ip:8080",
    "username": "proxy_user",
    "password": "proxy_pass"
})
```

### CAPTCHA Integration (Production)
```python
# Option A — 2Captcha (in automation/reddit_account.py):
pip install 2captcha-python

from twocaptcha import TwoCaptcha
solver = TwoCaptcha('YOUR_2CAPTCHA_API_KEY')
result = solver.hcaptcha(
    sitekey='REDDIT_HCAPTCHA_SITE_KEY',
    url='https://www.reddit.com/register/'
)
token = result['code']

# Option B — CapSolver:
pip install capsolver

import capsolver
capsolver.api_key = "YOUR_CAPSOLVER_KEY"
solution = capsolver.solve({
    "type": "HCaptchaTask",
    "websiteURL": "https://www.reddit.com/register/",
    "websiteKey": "4c672d35-0701-42b2-88c3-78380b0db560"
})
```

---

## 🔁 Retry Mechanism

All automation functions use the `@retry_async` decorator (exponential backoff):
```python
@retry_async(max_attempts=3, delay_seconds=2.0, backoff_multiplier=2.0)
async def create_reddit_account(...):
    ...
```

Retries: 1st retry after 2s → 2nd after 4s → fails after 3rd attempt.

---

## 📋 Logging

All logs are written to:
- **Console** — INFO level and above  
- **`reddit_automation.log`** — DEBUG level and above (full detail)

Log format:
```
2024-01-15 10:30:45 | INFO     | reddit_automation.api | API: /create-account called for 'cool_user_42'
2024-01-15 10:30:52 | INFO     | reddit_automation.account | ✓ Account 'cool_user_42' created successfully!
```

---

## 🌐 Deployment

### Option 1: Render.com (Recommended Free Option)

1. Push this repo to GitHub:
```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USERNAME/reddit-automation.git
git push -u origin main
```

2. Go to [render.com](https://render.com) → **New** → **Web Service**
3. Connect your GitHub repository
4. Render auto-detects `render.yaml` and configures the service
5. Click **Deploy** — your API will be live at `https://reddit-automation-api.onrender.com`

> **Note:** Free tier services sleep after 15 minutes of inactivity (first request takes ~30s to wake).

### Option 2: Railway.app

1. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**
2. Select your repository
3. Railway auto-detects the `Dockerfile` and deploys
4. Set environment variables in the Railway dashboard

### Option 3: Fly.io

```bash
# Install flyctl CLI
curl -L https://fly.io/install.sh | sh

# Deploy
flyctl launch --name reddit-automation-api
flyctl deploy
```

### Docker (Self-hosted)

```bash
# Build image
docker build -t reddit-automation .

# Run container
docker run -d \
  -p 8000:8000 \
  -v $(pwd)/sessions:/app/sessions \
  --name reddit-api \
  reddit-automation

# Check logs
docker logs -f reddit-api
```

---

## 🧪 Example curl Requests

```bash
# Create account
curl -X POST http://localhost:8000/create-account \
  -H "Content-Type: application/json" \
  -d '{"username": "cool_user_42", "password": "SecurePass123!", "email": "user@example.com"}'

# Join subreddit
curl -X POST http://localhost:8000/join-subreddit \
  -H "Content-Type: application/json" \
  -d '{"username": "cool_user_42", "subreddit": "startups"}'

# Create post
curl -X POST http://localhost:8000/create-post \
  -H "Content-Type: application/json" \
  -d '{
    "username": "cool_user_42",
    "subreddit": "startups",
    "title": "My first automated post",
    "content": "This post was created using an automation bot."
  }'
```

---

## ⚠️ Important Notes

- **Legal**: Reddit's Terms of Service prohibit automated account creation and spam. Use this project responsibly, for educational purposes, and in compliance with Reddit's API rules and ToS.
- **CAPTCHA**: Reddit actively uses hCaptcha. Without a CAPTCHA-solving service, the `/create-account` endpoint will fail in headless mode.
- **Rate Limits**: Reddit rate-limits account creation. Use residential proxies and add longer delays between account creations.
- **Session Storage**: Sessions are saved locally in `sessions/`. On Render free tier with ephemeral storage, sessions will not persist across deployments — use a persistent disk or external storage (Redis, S3).

---

## 📄 License

MIT License — use freely with attribution.
