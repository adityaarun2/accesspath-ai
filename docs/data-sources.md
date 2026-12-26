# Data sources

| Source | Used for | How it is read | Status |
|---|---|---|---|
| [MTA elevator feed](https://api.mta.info/) | Current and planned elevator outages | Live, on every visit | Connected |
| MTA equipment feed | What each elevator serves, official alternatives | Bundled, rebuilt by hand | Snapshot |
| [NY Open Data, subway stations](https://data.ny.gov/Transportation/MTA-Subway-Stations/39hk-dx4f) | Which stations are listed as accessible | Bundled | Snapshot |
| [NYC street closures](https://data.cityofnewyork.us/Transportation/Street-Closures-due-to-construction-activities-by-/i6b5-j7bu) | Street work next to campus buildings | Live | Connected |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL) | Paths, stairs, entrances, outlines | Bundled | Snapshot |
| Columbia May 2019 access map | Four access statements | Quoted by hand | Old, not re-checked |
| [Columbia accessibility alerts](https://operations.cufo.columbia.edu/accessibility-alerts) | Campus outages | Not read | **Not connected** |

## Columbia's alerts are not connected

Columbia's sites answer automated requests with a Cloudflare challenge (HTTP 403, checked 26 December 2026). We do not work around it. As a result:

- The app says on every campus answer that it cannot see those alerts, and links to them.
- People can paste an alert they received. It is parsed, dated and checked like any other notice, and labelled as unverified.
- The seven Columbia statements in `curated.json` were quoted from search engine results, not from the pages themselves.

To connect it, ask Columbia Facilities for a feed, an allow-listed client, or permission to process their email alerts. `notice_parser.py` already turns that text into structured notices. Add a feed entry in `snapshot.py` and the rest follows.

## Refreshing

- The site reads the live feeds on load and every ten minutes while open.
- A GitHub Action stores an hourly snapshot on the `data` branch. It supplies history and a fallback. GitHub can delay scheduled runs.
- An empty or malformed reply counts as a failure. The previous notices are kept and marked out of date after three hours.
- When a source stops listing an outage, people monitoring it are told to confirm, because delisting is not proof of repair.

Rebuild bundled data with `python scripts/build_campus_graph.py` and `python scripts/build_transit_reference.py`.
