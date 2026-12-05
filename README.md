# AIRIS — Real-Time Airfare Price Index for India (SIH26056 · MoSPI)

**AIRIS** is an official-grade statistical bulletin and quote-lineage audit platform built for the **Ministry of Statistics and Programme Implementation (MoSPI)** under **Smart India Hackathon 2026 (SIH26056)**.

Unlike consumer flight trackers or naive average fare metrics that mistake sold-out low-fare buckets for true price inflation, AIRIS computes matched-model **GEKS-Jevons** and **Time Product Dummy (TPD)** price indexes across India's domestic route network—backed by immutable SQLite quote lineage, strict worst-of coverage grading (`A`–`D`), and a physically isolated **Synthetic Truth Lab**.

---

## Key Statistical & Engineering Features

- **Matched-Model Estimators:**
  - **Level 1:** Elementary Jevons geometric means per `(route, carrier, cabin, product_identity, horizon, source)` cell.
  - **Level 2:** 13-period rolling **GEKS-Jevons** (Mean, Movement, and Window splice) alongside **Time Product Dummy (WLS)** regression and explicit Naive Mean mix-shift decomposition.
- **Stratified PPS Sampling Frame:** 50 Indian domestic routes across `metro_trunk`, `metro_tier2`, and `thin_regional` strata with Horvitz-Thompson weights and fixed advance-purchase horizons (`1, 7, 14, 21, 30, 45, 60` days).
  - **Series A:** Fixed 21-day booking horizon (headline index).
  - **Series B:** Fixed departure date (advance-purchase curve).
- **3-Tier Product Identity & Outlier Control:** Resolves `fare_basis` -> `rbd` -> `surrogate` in strict order, removes within-run duplicates, excludes degraded canary runs, and flags outliers via a robust MAD filter (`|ln(p) - med| / (1.4826 * MAD) > 3.5`).
- **Honest Statistical Governance:**
  - **Strict Worst-Of Coverage Grade (`A`–`D`):** Evaluates matched observations, contributing cells, thin-cell share, surrogate share, and spliced share without compensatory averaging.
  - **Unbridged Gaps:** Missing periods and degraded runs are surfaced as explicit `null` breaks rather than interpolated.
  - **Append-Only Immutable Raw Layer:** `raw_quote` is locked at the SQLite level with `BEFORE UPDATE` and `BEFORE DELETE` triggers.
  - **Politeness Audit:** Separately logs `robots_allowed` vs. `request_succeeded` alongside HTTP status and per-host rate limits.
- **Physical Origin Isolation & Truth Lab:** Strict SQLite guards prevent mixing `real.db` and `synthetic.db`. Six controlled scenarios (`steady_trend`, `festival_spike`, `heavy_mix_shift`, `missing_days`, `route_entry_exit`, `outlier_burst`) verify truth recovery against known generative paths.
- **100% Offline Frontend & Official Exports:** React 18 + TypeScript + Apache ECharts + TanStack Table with locally bundled `@fontsource` IBM Plex fonts (zero external CDN requests) and machine-readable **CSV**, **JSON**, and **SDMX v2** exports.

---

## Architecture

```text
e:\AIRIS (SIH 2026)\
├── backend/
│   ├── cli.py                 # Operational CLI (init-db, bootstrap, seed-real, collect-*, ingest-*, serve)
│   ├── requirements.txt       # Python dependencies for Render / pip
│   ├── pyproject.toml         # Package & pytest configuration
│   ├── db/                    # SQLite schema.sql, immutability triggers, real/synthetic isolation guards
│   ├── frame/                 # 50-route stratified PPS seed, horizons, QuerySpec generator
│   ├── collect/               # Polite HTTP collector, canary checks, SerpApi/Travelpayouts/CSV adapters
│   ├── normalise/             # Pure-function normaliser (cell identity, dedup, MAD outlier filter)
│   ├── index/                 # Elementary Jevons, rolling GEKS, TPD WLS, grades, vintages, contributions
│   ├── synthetic/             # 6-scenario Controlled Truth Lab evaluator
│   ├── serve/                 # FastAPI HTTP API + static SPA mount for frontend/dist
│   └── tests/                 # Pytest suite (16 tests)
└── frontend/
    ├── src/api/               # Typed HTTP client + realistic offline mock fixtures
    ├── src/components/        # Statistical badges, origin banners, ECharts wrappers
    ├── src/pages/             # All 9 official bulletin & lineage audit views
    └── dist/                  # Production static bundle served by FastAPI
```

---

## Local Setup & Single-Process Run

### 1. Build the Frontend (`frontend/`)
```powershell
cd frontend
npm.cmd install
npm.cmd run build
```
*(In `frontend/.env`, keep `VITE_API_BASE_URL=` blank and `VITE_USE_MOCKS=false` for same-origin FastAPI serving, or set `VITE_USE_MOCKS=true` for frontend-only fixture preview.)*

### 2. Initialise Databases & Start Backend (`backend/`)
```powershell
cd backend
pip install -r requirements.txt
python cli.py bootstrap
python cli.py serve --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`** in your browser. FastAPI serves both the REST API and the compiled `frontend/dist/` UI from a single process.

---

## Live & Historical Data Ingestion

API keys belong **only** in `backend/.env` or shell environment variables (never in `frontend/.env`).

- **SerpApi Google Flights (Live Indian Domestic Fares):**
  ```powershell
  # Set SERPAPI_API_KEY in backend/.env
  python cli.py collect-serpapi --overwrite --max-routes 10
  ```
- **Travelpayouts Aviasales v3 API:**
  ```powershell
  # Set TRAVELPAYOUTS_TOKEN in backend/.env
  python cli.py collect-travelpayouts --overwrite --max-routes 12
  ```
- **Real Historical Airfare CSV Dataset (No API Key Required):**
  ```powershell
  python cli.py ingest-csv --file "path\to\indian_flights.csv" --overwrite
  ```

---

## Deploying the Backend on Render

Create a **Web Service** on [Render](https://render.com) pointing to this repository with the following settings:

| Setting | Value |
| :--- | :--- |
| **Root Directory** | `backend` |
| **Runtime** | `Python 3` |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `python cli.py bootstrap && uvicorn serve.app:app --host 0.0.0.0 --port $PORT` |
| **Health Check Path** | `/health` |

### Environment Variables on Render
- **Optional (Live Collection):** `SERPAPI_API_KEY` or `TRAVELPAYOUTS_TOKEN`
- **Optional (CORS):** `AIRIS_CORS_ORIGINS` (defaults to `*` for read-only `GET` endpoints; restrict to your deployed frontend domain such as `https://airis-ui.onrender.com` in production)
- **Optional (Persistent Disk):** If you attach a Render Persistent Disk mounted at `/var/data`, set:
  - `AIRIS_REAL_DB=/var/data/real.db`
  - `AIRIS_SYNTHETIC_DB=/var/data/synthetic.db`

### Connecting a Separately Hosted Frontend
If you deploy `frontend/` as a separate Static Site (e.g., on Render Static Sites / Vercel), set in the frontend build environment:
```env
VITE_API_BASE_URL=https://<your-render-backend>.onrender.com
VITE_USE_MOCKS=false
```

---

## Verification & Tests

- **Backend (`backend/`):**
  ```powershell
  pytest -v
  ```
- **Frontend (`frontend/`):**
  ```powershell
  npx.cmd tsc --noEmit
  npm.cmd run test
  npm.cmd run build
  ```
