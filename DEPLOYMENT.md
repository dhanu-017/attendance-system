# Production Deployment Guide

## Required environment variables

Set these in the hosting provider. Do not commit `.env`.

- `FLASK_SECRET_KEY` — long random secret.
- `ADMIN_USERNAME` — production admin username.
- `ADMIN_PASSWORD` — strong production admin password.
- `OPENROUTER_API_KEY` — server-side OpenRouter API key.
- `APP_ENV=production`
- `APP_URL=https://your-public-domain`
- `DATABASE_URL` — Neon PostgreSQL connection string.
- `FRONTEND_ORIGIN` — exact deployed React Static Site origin for credentialed CORS.

## Render

1. Push this project to a private GitHub repository.
2. Create the existing Render Web Service from the repository and retain its Python build/start commands.
3. Build command: `pip install -r requirements.txt`.
4. Start command: `gunicorn -c gunicorn.conf.py app:app`.
5. Add the environment variables above.
6. Keep the existing Neon PostgreSQL database configured through `DATABASE_URL`.
7. Set the health check path to `/healthz`.
8. Deploy and verify `/healthz` returns `{"status":"ok"}`.
9. Create a Render Static Site from the same repository for the React frontend.
10. Set its build command to `npm ci --prefix frontend && npm run build --prefix frontend` and publish directory to `frontend/dist`.
11. Set `VITE_API_BASE_URL` to the existing Flask Web Service's HTTPS URL and configure the SPA rewrite `/*` to `/index.html`.
12. Set `FRONTEND_ORIGIN` on the Flask service to the exact Static Site origin, then verify the frontend can log in and access its protected routes.
13. Open the HTTPS frontend on a phone and grant camera permission.

## Database backup

If SQLite is used in production, back up `attendance.db` regularly. A persistent disk protects against ordinary deploys/restarts but is not a replacement for backups.

## Browser scanner

The hosted scanner uses the browser camera. HTTPS is required for mobile camera access. The OpenRouter API key remains server-side and is never sent to the browser.

## Local React development

Start Flask on port 5000, then set `VITE_API_BASE_URL=http://127.0.0.1:5000` in `frontend/.env.local` and run:

	npm ci --prefix frontend
	npm run dev --prefix frontend

The React app uses credentialed requests and Flask session cookies. Do not put backend secrets in Vite environment variables. The existing Flask routes and Jinja templates remain available during the frontend migration and rollback.
