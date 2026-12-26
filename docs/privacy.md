# Privacy

**Public site.** Questions, settings, plans, calendar files and alerts stay in the browser. There is no account, analytics or cookie. The browser contacts GitHub (site files and snapshot), jsDelivr (the Python runtime), the MTA and NYC Open Data. None of those requests contains a question or plan. "Delete my settings and plans" clears everything.

**Calendar files** are read only after a box is ticked. Title, place, time and weekly repeats are kept if the person chooses to monitor them. Notes and attendees are never stored.

**Self-hosted server.** Stores a hashed random token, plans, alerts and an optional email address. `DELETE /me` removes all of it. Logs hold counts, statuses and timings, never request text; a test checks this. If a language model is configured, request text is sent to that provider, so tell your users.

We ask what access someone needs, never why.
