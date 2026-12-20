# AI Usage Log

## AI Tools Used
- **Antigravity (Gemini)**: Used for dataset inspection, designing the SQLite schema and ETL normalization rules, implementing the Python `ThreadingHTTPServer` backend, building the responsive HTML/CSS/JS frontend, and writing documentation.

## Tasks Performed Using AI
1. Analyzed `bdms.csv`, `outlets.csv`, `billing-monthly.csv`, and `visit-log.csv` to identify nulls, duplicate `Outlet Code`s, town aliases, and mixed date formats.
2. Generated `db_init.py`, `app.py`, and `static/` (`index.html`, `styles.css`, `app.js`).
3. Wrote end-to-end API and SQLite persistence verification scripts.

## How AI-Generated Outputs Were Verified
- Ran `python db_init.py` and queried `bdm_planner.db` directly to confirm row counts (12 BDMs, 820 outlets, 2,142 billing rows, 5,904 visits) and `0` unmapped outlets.
- Started `app.py` and executed automated HTTP requests against `/api/bdms`, `/api/bdm/BDM001/dashboard`, `/api/outlet/OA0815`, and `POST /api/visits`, then verified the inserted visit record in SQLite.

## Genuine AI Mistakes & Corrections
1. **Test Script f-string SyntaxError**: During the automated end-to-end test script generation, the AI wrote an inline Python f-string containing a double-quoted dictionary key inside a single-quoted f-string with an accidental backslash, causing a `SyntaxError: f-string expression part cannot include a backslash` in Python 3.11. Identified immediately on execution and fixed by extracting `oc = top_outlet['outlet_code']` before the f-string.
2. **Conflating Missing Billing with Actual Zero Billing**: In the initial implementation, `compute_outlet_priority` and the frontend defaulted missing monthly billing rows to `0.0`, making 328 unbilled outlets indistinguishable from the 41 explicit `₹0` billing rows. Identified during dataset verification against SQLite and corrected by returning `None` (`has_record: false`) for missing months and `0.0` (`₹0`) for actual zero-value rows, and updating priority/checklist text to prompt investigation of missing records rather than assuming a confirmed sales decline.

3. **Prolonged Missing Billing & Visit Prep Error Handling (Identified & Audited by ChatGPT)**:
   - **ChatGPT's Contribution**: Independently audited the prioritization logic and Visit Prep UI, identifying that outlets with earlier positive billing followed by prolonged missing records (such as Ram Communications, `OA0689`) were still scored `0` ("Healthy active account"), and that `openOutlet` in `static/app.js` lacked `try/catch` error handling when the backend was unavailable.
   - **Resolution & Verification**: Updated `compute_outlet_priority` and `generate_checklist` in `app.py` to flag prolonged missing billing after positive billing as a potential reactivation opportunity (verified via `GET /api/outlet/OA0689` returning `Medium (30)`), and added `try/catch` error handling with a Retry button in `static/app.js`.
