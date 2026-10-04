# Neon PostgreSQL setup

## 1. Create the local environment

From this project folder:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

## 2. Create `.env`

Copy `.env.example` to `.env` and put your real Neon connection string in:

    DATABASE_URL=postgresql://USERNAME:PASSWORD@HOST/DATABASE?sslmode=require

Also keep the OpenRouter environment variable(s) from your original working project.

Do NOT commit `.env` to GitHub.

## 3. Test the Neon database

    python3 -c "from database import init_db; init_db(); print('Neon database initialized successfully')"

Expected output:

    Neon database initialized successfully

## 4. Start the app

    python3 app.py

Then open:

    http://127.0.0.1:5000

## 5. Render

Add DATABASE_URL to Render Environment Variables using the same Neon connection
string. Keep your OpenRouter variable(s) there as well.

IMPORTANT:
This version uses Neon PostgreSQL. It does not automatically import records
from your old SQLite attendance.db. Migrate old data before switching the
production service if you need the historical records.
