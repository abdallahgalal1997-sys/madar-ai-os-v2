# MADAR V2 foundation — 0.120.0-dev.6

Base: 0.120.0-dev.5. All existing Python business modules and database schema are unchanged (only release metadata changed). Existing Web panels are retained. This is a development build, not a production acceptance release.

## Delivered
- Shared shell: responsive desktop sidebar, mobile drawer and bottom navigation, section index, notification entry, current-page state.
- Management daily dashboard: company-scoped existing reports/followups and workspace APIs; monetary totals and current balances are clearly distinguished; manual refresh retrieves fresh workspace counts.
- Rep daily dashboard: existing `/today` API, planned visits, collection, custody, pending followups and delivery forms; shortcut routing to existing actions.
- Existing four themes, branding and font preferences retained, compact styling and refreshed login and master overview.

## Scope limits
- Existing customer, sales, stock, accounting and other detailed panels are not yet individually redesigned. No new operational roles, multiple-item invoice engine, universal search, offline sales, GPS changes, or migration changes are claimed. Master overview is a styling/summary update, not a new configuration engine.
- The user-provided Fares screenshots are reference material only. No Fares production data or code was imported. No live deployment performed.

## Validation
- Node syntax check and 3 existing tracking dashboard JS tests passed.
- Existing workflow tests selected by `today` (2), `appearance` (2), `master_branding` (1) passed on SQLite.
- Chromium desktop 1440px and mobile viewport 390px with a temporary real SQLite server and seeded synthetic transactions. Local browser URL navigation was blocked in the environment, so the browser DOM was loaded from the actual HTML/CSS/JS and a test-only fetch bridge forwarded API requests to the real HTTP server. Owner (desktop and mobile), rep and accountant (mobile) login, dashboard, theme switch, navigation and notification entry passed; master login/overview loaded. This is not a normal-browser network/cookie/CSP or device acceptance test. The production source contains no test bridge. The complete regression suite, real Android/GPS and PostgreSQL were not run.

## Local Termux trial
Stop the old server (Ctrl+C). Unzip the archive in a separate directory. Run the server using a separate fresh DB, or copy the existing local DB using SQLite backup API before starting the new version. Do not copy a live SQLite database by blindly copying the file. Keep the old source and database untouched. Run `python -m pip install tzdata` if required on Android, then `python -m madar.server` from the project folder. For a fresh DB only, create a master with `python -m madar.server --create-master admin@madar.local` before running the server.
