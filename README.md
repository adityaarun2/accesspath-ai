# AccessPath AI

Accessibility, planned ahead. AccessPath checks whether an elevator outage, closure or blocked path will affect your trip to Columbia University's Morningside campus, and shows the documented alternative with its source. Ask in plain words, save your classes, and see what changed.

### [Open the live demo →](https://adityaarun2.github.io/accesspath-ai/)

No account or API key needed.

![AccessPath homepage with a question box and a drawing of campus](docs/screenshot.png)

## What it does

- **Checks a journey.** Finds the place and time in your question, looks for disruptions in effect then, and links to its sources.
- **Finds a step-free path** across campus on OpenStreetMap data, with written directions.
- **Watches your plans.** Add a class or import an `.ics` calendar. Plans stay on your device.
- **Prepares events and messages.** Builds a venue checklist and drafts an email. It never sends anything.

## How it is built

A Python agent plans which tools to run, resolves conflicting notices by time, and verifies each claim against its source. It runs in the browser through Pyodide, so the public site needs no server.

Python, NumPy and Pydantic · Next.js, TypeScript and Tailwind CSS · optional FastAPI, PostgreSQL and Docker server · GitHub Actions and Pages

## Run it

Python 3.12 and Node 20 or later.

```
pip install -e ".[server,dev]" && pytest
python scripts/build_web_assets.py
cd frontend && npm install && npm run dev
```

For the optional server, run `docker compose up --build`.

## Results

107 held-out scenarios. The campus notices are synthetic, so these numbers compare designs and do not predict real-world accuracy.

| | Accuracy | Irrelevant alerts |
|---|---:|---:|
| Agent without temporal reasoning | 68.2% | 50.0% |
| Full agent | 97.2% | 1.8% |

[Method, retrieval, classifier and language model results](docs/evaluation.md), including what did not work.

## Limits

- **Columbia's own alerts are not connected.** Its site refuses automated access, so the app links to the alerts page and says when it cannot confirm something. Subway elevator outages and street work are live.
- Campus access facts come from Columbia's 2019 map and were not re-checked.
- The public site cannot alert you while it is closed, and uses no language model.
- The first visit downloads about 15 MB, because the engine runs in the browser.
- Not tested with people who use assistive technology.

## More

[Architecture](docs/architecture.md) · [Data sources](docs/data-sources.md) · [Deployment](docs/deployment.md) · [Accessibility](docs/accessibility.md) · [Privacy](docs/privacy.md)

MIT licence. Map data © OpenStreetMap contributors. Not affiliated with Columbia University or the MTA.
