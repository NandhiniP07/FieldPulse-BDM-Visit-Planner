# BDM Intelligent Outlet Visit Planner

A lightweight, mobile-friendly web application built for Business Development Managers (BDMs) distributing Apple iPhones across Tamil Nadu. It turns raw outlet, billing, and visit-log CSVs into an actionable daily visit queue, explainable priority reasons, <=5-item personalized conversation checklists, and persistent field visit outcome logging.

## 1. Business Problem & Proposed Solution
- **Problem**: 12 BDMs manage ~820 retail outlets across Tamil Nadu, with only ~290 actively billing in a given month. Existing visit logs are unreliable, and BDMs lack a fast, field-ready way to decide *which* outlet to visit, *why*, *what* to discuss, and *what* follow-up to record.
- **Solution**: A BDM-first web app (not a management surveillance dashboard) that:
  1. Scopes the view to the selected BDM's territory.
  2. Ranks outlets using an explainable 0–100 priority score with human-readable reasons.
  3. Shows 6-month billing trends (Feb–Jul 2026), MoM comparisons, and recent visit history.
  4. Generates a personalized <=5-item conversation checklist based on outlet type, billing trend, credit terms, and last visit remarks.
  5. Captures minimal, persistent visit outcomes (purpose, challenges, agreed actions, follow-up date).

## 2. Why This Workflow Was Selected
We focused on **Intelligent Outlet Visit Planning and Preparation** end-to-end rather than building a broad management BI dashboard. Field BDMs need answers in seconds on a phone before walking into a store: *Who needs me most today, what happened last month, and what should I say?*

## 3. Technology Choices & Justification
- **Backend**: Python 3.11 standard library (`http.server.ThreadingHTTPServer`, `sqlite3`, `csv`, `json`). Zero external dependencies—runs on any clean machine with Python 3.11+ in one command.
- **Database**: SQLite (`bdm_planner.db`), auto-initialized from `data/*.csv` on first run.
- **Frontend**: Vanilla HTML5, CSS3, and ES6 JavaScript. Mobile-first responsive layout, fast load times, no build step or Node.js required.

## 4. Dataset Analysis & Data-Processing Decisions
Original CSVs are preserved untouched in `data/`:
- `bdms.csv` (12 rows): `BDM004` has phone `0` and `BDM005` has a blank phone; normalized to empty string.
- `outlets.csv` (821 rows):
  - **Duplicates**: Deduplicated by `Outlet Code` (820 unique outlets).
  - **Missing Names**: 9 rows lacked `Outlet Name`; fallback to `Outlet <Outlet Code>`.
  - **Town Aliases**: Normalized inconsistent casing/abbreviations (`Madras`→`Chennai`, `Cbe`→`Coimbatore`, `Mdu`→`Madurai`, `Tanjore`→`Thanjavur`, `Nellai`→`Tirunelveli`, `Trichy`/`Tiruchirappalli`→`Trichy`, `Tiruppur`→`Tirupur`), resulting in 0 unmapped outlets across the 12 BDM territories.
  - **Status & Credit Days**: Normalized mixed casing (`ACTIVE`/`active`→`Active`, `COD`→`0`, `30 days`→`30`).
- `billing-monthly.csv` (2,142 rows): Covers `2026-02` through `2026-07`. Includes 41 explicit `0`-value rows, while 328 outlets have no billing rows at all. The app distinguishes **actual `₹0` billing** from **missing billing records (`— No record`)**.
- `visit-log.csv` (5,904 rows): Covers `2026-05-01` through `2026-07-31` (3 months, vs 6 months of billing). Mixed date formats (`DD/MM/YYYY`, `YYYY-MM-DD`) normalized to ISO `YYYY-MM-DD`; missing `Outlet Name` backfilled from `outlets.csv`. Many entries lack duration or remarks, which is communicated in the UI.

## 5. Application Architecture
- `db_init.py`: ETL script that cleans `data/*.csv` and builds `bdm_planner.db`.
- `app.py`: `ThreadingHTTPServer` serving static files (`static/`) and REST endpoints:
  - `GET /api/bdms`
  - `GET /api/bdm/<bdm_code>/dashboard`
  - `GET /api/outlet/<outlet_code>`
  - `POST /api/visits`
- `static/`: `index.html`, `styles.css`, `app.js`.

## 6. Prioritization Logic (Explainable)
Each outlet receives a 0–100 score (`High` >= 50, `Medium` 25–49, `Low` < 25) relative to the latest dataset month (`2026-07`) and reference date (`2026-07-31`):
- **Declining Billing**: +35 if Jul=0 after Jun>0; +30 if MoM drop >=50%; +20 if MoM drop 20–49%.
- **Account Status**: +20 if `Hold`; +20 if `Dormant`/`Inactive` with prior 6-month billing (warm reactivation); +10 if `Dormant`/`Inactive` with no 6-month billing (cold reactivation, ranked below bleeding active accounts); +10 if no billing records exist in `Feb–Jul 2026`.
- **High-Value Account**: +15 if 6-month total >= ₹5.00L.
- **Visit Gap**: +20 if >=45 days since last visit (or never visited); +10 if 21–44 days.

## 7. Installation & Execution
```powershell
python app.py
```
Then open `http://127.0.0.1:8000` in your browser. (`bdm_planner.db` is created automatically on first run.)

## 8. Assumptions
- `2026-07` is the current/latest billing month, and `2026-07-31` is the reference date for visit-gap calculations.
- Each BDM owns all outlets whose normalized `Town` matches their `Territory`.

## 9. Testing & Validation
- Verified `db_init.py` loads 12 BDMs, 820 unique outlets (0 unmapped), 2,142 billing rows, and 5,904 visit rows.
- Tested `/api/bdms`, `/api/bdm/BDM001/dashboard`, `/api/outlet/OA0815`, and `POST /api/visits` end-to-end, confirming new visits persist in `bdm_planner.db`.

## 10. Features Deliberately Left Out
- **GPS-based check-in enforcement**: Adjacent retail outlets share proximity, so GPS cannot reliably distinguish them or prove a meaningful conversation occurred. Instead, the app focuses on capturing concrete challenges and agreed actions.
- **Management surveillance / territory heatmaps**: Deliberately excluded to keep the tool focused on helping BDMs in the field.

## 11. Known Limitations & Future Improvements
- **Limitations**: Single-file SQLite concurrency; no user authentication (BDM is selected via dropdown); the <=5-item conversation checklist is a client-side preparation aid (not persisted to SQLite, whereas visit outcomes, challenges, and agreed actions are persisted).
- **Future Improvements**: Offline-first PWA caching for low-connectivity areas, role-based login, and automated follow-up reminders.


## Recent Fixes & Verification

1. **Prolonged Missing Billing Prioritization (`app.py`)**:
   - Updated `compute_outlet_priority` and `generate_checklist` to detect outlets with previous positive billing followed by 2+ consecutive months of missing billing records (without treating missing records as confirmed `₹0` billing).
   - **Verified**: `GET /api/outlet/OA0689` (Ram Communications, ₹68.0K in `2026-02` with missing records in `2026-03`–`2026-07`) now returns `Medium` priority (`30`) with a reactivation/investigation reason and a matching checklist item.
2. **Visit Prep API Error Handling (`static/app.js`)**:
   - Wrapped `openOutlet` fetch/JSON parsing in `try/catch` with `res.ok` validation, displaying a clear error message and a **Retry** button when the backend is unavailable instead of remaining stuck on `"Loading outlet visit prep..."`.
