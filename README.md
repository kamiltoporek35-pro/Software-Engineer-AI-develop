# Job Scraper

## Setup

```bash
# Backend
python -m venv venv
venv\Scripts\activate   # Windows
# source venv/bin/activate   # macOS/Linux
pip install -r requirements.txt

# Copy env and set DATABASE_URL, REDIS_URL, OPENAI_API_KEY (optional), AUTH_SECRET_KEY
copy env.example .env

# Migrations
alembic upgrade head

# Frontend
cd frontend
npm install
```

## Run

```bash
# API server (port 8000)
python start_server.py

# Worker (Redis required for queue)
python run_worker.py

# Frontend (port 5173)
cd frontend && npm run dev
```

## Test

```bash
pytest
```
