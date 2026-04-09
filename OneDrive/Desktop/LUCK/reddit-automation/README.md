# 🤖 Reddit Automation API

A **production-ready Reddit automation backend** built with **FastAPI + Playwright**.

This API automates Reddit actions such as:

- Creating Reddit accounts
- Joining subreddits
- Creating posts automatically

All functionality is exposed through **REST APIs** with built-in **anti-detection mechanisms**.

---

# 🌐 Live Demo

Live API  
https://reddit-automation-api.onrender.com/

Swagger Documentation  
https://reddit-automation-api.onrender.com/docs

ReDoc Documentation  
https://reddit-automation-api.onrender.com/redoc

Health Check  
https://reddit-automation-api.onrender.com/health

---

# 🖥️ Screenshots

## Landing Page

<img width="1742" height="1233" alt="image" src="https://github.com/user-attachments/assets/df3be3fb-6e79-4eb2-b908-a45ffc27db04" />


## API Documentation (Swagger UI)

<img width="2835" height="1462" alt="image" src="https://github.com/user-attachments/assets/1b15cbef-fa0f-4f07-937f-43304d4e5e4c" />


---

# 🚀 Features

- Reddit account creation automation
- Subreddit joining automation
- Reddit post creation automation
- FastAPI backend
- Playwright browser automation
- Anti-bot detection mechanisms
- Human-like typing simulation
- Random delays between actions
- Proxy support
- Retry mechanism
- Logging system
- Docker support
- Deployable on Render / Railway / Fly.io

---

# 📦 Project Structure

```
reddit-automation/
│
├── main.py
│
├── automation/
│   ├── reddit_account.py
│   ├── join_subreddit.py
│   └── create_post.py
│
├── utils/
│   ├── browser.py
│   └── helpers.py
│
├── sessions/
│
├── requirements.txt
├── Dockerfile
├── render.yaml
└── README.md
```

---

# ⚙️ Setup Instructions

## Prerequisites

- Python 3.11+
- pip

---

## 1️⃣ Clone Repository

```
git clone https://github.com/YOUR_USERNAME/reddit-automation-api.git
cd reddit-automation-api
```

---

## 2️⃣ Create Virtual Environment

Windows

```
python -m venv venv
venv\Scripts\activate
```

Mac/Linux

```
python3 -m venv venv
source venv/bin/activate
```

---

## 3️⃣ Install Dependencies

```
pip install -r requirements.txt
```

---

## 4️⃣ Install Playwright Browser

```
playwright install chromium
```

Linux only

```
playwright install-deps chromium
```

---

## 5️⃣ Run Server

```
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

API will run at

```
http://localhost:8000
```

---

# 📖 API Documentation

Swagger UI

```
http://localhost:8000/docs
```

ReDoc

```
http://localhost:8000/redoc
```

---

# 🔌 API Endpoints

## POST /create-account

Creates a Reddit account via browser automation.

Request

```
{
 "username": "cool_user_42",
 "password": "SecurePass123!",
 "email": "user@example.com"
}
```

Response

```
{
 "status": "success",
 "username": "cool_user_42",
 "message": "Account created successfully. Session saved."
}
```

---

## POST /join-subreddit

Joins a subreddit using saved browser session.

Request

```
{
 "username": "cool_user_42",
 "subreddit": "startups"
}
```

Response

```
{
 "subreddit": "startups",
 "joined": true,
 "status": "success",
 "message": "Successfully joined r/startups"
}
```

---

## POST /create-post

Creates a text post in a subreddit.

Request

```
{
 "username": "cool_user_42",
 "subreddit": "startups",
 "title": "My first automated post",
 "content": "This post was created using automation."
}
```

Response

```
{
 "status": "posted",
 "post_url": "https://reddit.com/...",
 "subreddit": "startups",
 "title": "My first automated post"
}
```

---

# 🛡️ Anti-Detection Mechanisms

| Mechanism | Description |
|----------|-------------|
Random User-Agent | Rotates browser fingerprints |
Human Typing | 50–200ms delay per keystroke |
Random Delays | Random sleep between actions |
Webdriver Masking | navigator.webdriver hidden |
Viewport Randomization | Realistic browser resolution |
Proxy Support | Optional rotating proxies |

---

# 🤖 CAPTCHA Handling

Reddit uses **hCaptcha**.

Two supported modes:

### Manual Mode
Browser opens and user manually solves captcha.

### API Mode

External services like:

- 2Captcha
- CapSolver

Example

```
pip install 2captcha-python
```

---

# 🔁 Retry Mechanism

Automation uses exponential backoff:

```
@retry_async(max_attempts=3, delay_seconds=2.0)
```

Retries

```
1st retry → 2 seconds
2nd retry → 4 seconds
```

---

# 📋 Logging

Logs are written to

```
Console (INFO)
reddit_automation.log (DEBUG)
```

Example

```
2026-04-09 10:30:45 | INFO | reddit_automation.api | API called
```

---

# 🌐 Deployment

## Render

1. Push project to GitHub
2. Go to https://render.com
3. Create **New Web Service**
4. Connect repository
5. Deploy

Example live API

```
https://reddit-automation-api.onrender.com
```

---

# 🐳 Docker

Build image

```
docker build -t reddit-automation .
```

Run container

```
docker run -d -p 8000:8000 reddit-automation
```

---

# ⚠️ Disclaimer

This project is for **educational purposes only**.

Reddit may restrict automated activity.  
Always follow Reddit Terms of Service.

---

# 📄 License

MIT License
