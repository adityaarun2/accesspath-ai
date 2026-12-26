# Deployment

## Public site (GitHub Pages, free)

`ci.yml` tests every push, then builds `frontend/out` and deploys it from `main`. `refresh.yml` updates the `data` branch hourly. One-time setup: Settings → Pages → Source: GitHub Actions.

There are no secrets and no running costs. GitHub disables scheduled workflows in repositories with no activity for 60 days; re-enable it in the Actions tab. The site keeps working without it.

## Server (optional)

Needed for background monitoring while the site is closed, email alerts and language model support.

```
cp .env.example .env
docker compose up --build     # API on :8000, documentation at /docs
```

The image runs on any container host. Set `DATABASE_URL` to a PostgreSQL URL and `ALLOWED_ORIGINS` to the site's origin. Run one instance: the monitor runs inside the API process and the rate limiter is in memory.

To point the site at a server, build it with `NEXT_PUBLIC_API_URL=https://your-api`. Saved plans still stay on the device; accounts and email alerts are available through the API only.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | local SQLite | Storage |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated CORS origins |
| `REFRESH_MINUTES` | 15 | How often feeds and plans are checked |
| `REQUESTS_PER_MINUTE` | 30 | Limit per client address |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | off | OpenAI-compatible endpoint |
| `SMTP_URL`, `MAIL_FROM` | off | Email, as `smtp://user:password@host:587` |

## Maintenance

- Check the Refresh data workflow monthly.
- Rebuild the bundled map and station data each term.
- When Pyodide is upgraded in `engine-worker.js`, run the browser tests.
