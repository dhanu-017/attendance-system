# Production Deployment Guide

## Required environment variables

Set these in the hosting provider. Do not commit `.env`.

- `FLASK_SECRET_KEY` — long random secret.
- `ADMIN_USERNAME` — production admin username.
- `ADMIN_PASSWORD` — strong production admin password.
- `OPENROUTER_API_KEY` — server-side OpenRouter API key.
- `APP_ENV=production`
- `APP_URL=https://your-public-domain`
- `DATABASE_PATH=/var/data/attendance.db` when using a persistent disk.

## Render

1. Push this project to a private GitHub repository.
2. Create a Render Web Service from the repository.
3. Build command: `pip install -r requirements.txt`.
4. Start command: `gunicorn -c gunicorn.conf.py app:app`.
5. Add the environment variables above.
6. Attach a persistent disk mounted at `/var/data` if keeping SQLite.
7. Set the health check path to `/healthz`.
8. Deploy and verify `/healthz` returns `{"status":"ok"}`.
9. Open the HTTPS URL on a phone and grant camera permission.

## Database backup

If SQLite is used in production, back up `attendance.db` regularly. A persistent disk protects against ordinary deploys/restarts but is not a replacement for backups.

## Browser scanner

The hosted scanner uses the browser camera. HTTPS is required for mobile camera access. The OpenRouter API key remains server-side and is never sent to the browser.
