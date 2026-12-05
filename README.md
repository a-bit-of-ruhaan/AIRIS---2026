# AIRIS — Real-Time Airfare Price Index for India

**Official-Grade Statistical Bulletin & Quote-Lineage Audit Platform**  
Built for the **Ministry of Statistics and Programme Implementation (MoSPI)** · **Smart India Hackathon 2026 (SIH26056)**

[![Live Frontend](https://img.shields.io/badge/Frontend-Vercel-000000?style=flat-square&logo=vercel)](https://airis-2026.vercel.app)
[![Live Backend](https://img.shields.io/badge/Backend-Render-46E3B7?style=flat-square&logo=render)](https://airis-2026.onrender.com/health)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![React 18](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)

- **Live Dashboard:** [https://airis-2026.vercel.app](https://airis-2026.vercel.app)
- **Live API & Health Check:** [https://airis-2026.onrender.com/health](https://airis-2026.onrender.com/health)

---

## Overview & Problem Statement

Consumer flight trackers and naive average airfare metrics suffer from **composition (mix-shift) bias**: when low-fare inventory buckets sell out close to departure or during peak travel, a simple mean spikes artificially even if underlying airline tariffs have not changed.

**AIRIS** solves this by computing **matched-model price indexes** across India's domestic aviation network—tracking identical `(route, carrier, cabin, product_identity, advance_horizon, source)` cells over time using **13-period rolling GEKS-Jevons** and **Time Product Dummy (TPD)** weighted least-squares estimators, backed by immutable raw-quote lineage, strict worst-of coverage grading (`A`–`D`), and a physically isolated **Synthetic Truth Lab**.

---

## Key Features

### Statistical & Econometric Engine
- **Matched-Model Level 1 (Elementary Jevons):** Geometric mean of matched price relatives per elementary cell `(route, carrier, cabin, product_identity, horizon, source)`.
- **Matched-Model Level 2 (Rolling GEKS-Jevons):** 13-period rolling GEKS index supporting **Mean Splice**, **Movement Splice**, and **Window Splice** to prevent chain drift while handling product entry/exit.
- **Independent Cross-Check (TPD WLS):** Weighted least-squares Time Product Dummy regression ($\ln p_{c,t} = \alpha_c + \delta_t + \varepsilon_{c,t}$) reported alongside GEKS-Jevons to validate trend stability.
- **Explicit Mix-Shift Decomposition:** Computes Naive Mean alongside the headline index and quantifies the exact mix-shift distortion gap so evaluators can inspect composition bias directly.
- **Stratified PPS Sampling Frame:** 50 Indian domestic routes stratified across `metro_trunk`, `metro_tier2`, and `thin_regional` corridors using Horvitz-Thompson inverse-probability weights ($w_r \propto 1/\pi_r$).
- **Dual Index Series:**
  - **Series A (Headline):** Fixed 21-day advance-purchase horizon across weekly periods.
  - **Series B (Advance-Purchase Curve):** Fixed departure week across horizons (`1, 7, 14, 21, 30, 45, 60` days).

### Data Integrity, Governance & Auditability
- **3-Tier Product Identity Resolution:** Resolves `fare_basis` $\rightarrow$ `rbd` $\rightarrow$ `surrogate` in strict order, removing within-run duplicates and excluding degraded canary runs.
- **Robust Outlier Detection:** Per-cell Median Absolute Deviation (MAD) filter flagging observations where $|\ln(p) - \text{med}| / (1.4826 \times \text{MAD}) > 3.5$.
- **Strict Worst-Of Coverage Grading (`A`–`D`):** Evaluates matched observations, contributing cells, thin-cell share, surrogate share, and spliced share without compensatory averaging.
- **Honest Gap Policy:** Missing periods and degraded collection runs are surfaced as explicit `null` breaks rather than interpolated or smoothed over.
- **Append-Only Immutable Raw Layer:** `raw_quote` records are protected at the database level via `BEFORE UPDATE` and `BEFORE DELETE` immutability triggers.
- **Politeness & Compliance Logging:** Separately audits `robots_allowed`, `request_succeeded`, HTTP status codes, and per-host rate limits for every collection run.
- **Physical Real/Synthetic Isolation:** Hard schema/database boundaries prevent mixing `real` operational data (`airis_real` / `real.db`) with `synthetic` simulation data (`airis_synthetic` / `synthetic.db`).

### Verification & Official Dissemination
- **6-Scenario Synthetic Truth Lab:** Validates estimator recovery against known generative ground-truth paths (`steady_trend`, `festival_spike`, `heavy_mix_shift`, `missing_days`, `route_entry_exit`, `outlier_burst`).
- **9-View Statistical Bulletin UI:** Interactive Apache ECharts visualizations, TanStack Table lineage drilldowns, and locally bundled `@fontsource/ibm-plex-*` typography (zero external font/CDN dependencies).
- **Machine-Readable Exports:** One-click **CSV**, **JSON**, and **SDMX v2** downloads with embedded methodology metadata.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Sources["Data Sources & Adapters"]
        S1["SerpApi Google Flights"]
        S2["Travelpayouts Aviasales v3"]
        S3["Historical CSV Ingest"]
        S4["Synthetic Truth Generator"]
    end

    subgraph Pipeline["Backend Pipeline (Python / FastAPI)"]
        C["Polite Collector & Canary Checks"]
        N["Pure-Function Normaliser (3-Tier ID + MAD Filter)"]
        E["Index Engine (Jevons, GEKS, TPD, Grades, Vintages)"]
        API["FastAPI REST API + Static SPA"]
    end

    subgraph Storage["Isolated Storage"]
        DB1[("Real DB (airis_real / real.db)")]
        DB2[("Synthetic DB (airis_synthetic / synthetic.db)")]
    end

    subgraph UI["Frontend (Vercel / React 18)"]
        DASH["9-Page Bulletin & Audit Dashboard"]
    end

    S1 & S2 & S3 --> C --> N --> DB1
    S4 --> DB2
    DB1 & DB2 --> E --> API --> DASH
```

### Repository Structure

```text
AIRIS (SIH 2026)/
├── backend/
│   ├── cli.py                 # Operational CLI (init-db, bootstrap, collect-*, ingest-*, serve)
│   ├── requirements.txt       # Python runtime dependencies
│   ├── pyproject.toml         # Package & pytest configuration
│   ├── .env.example           # Backend environment template
│   ├── db/                    # SQLite/Postgres schema, immutability triggers, isolation guards
│   ├── frame/                 # 50-route stratified PPS seed, horizons, QuerySpec generator
│   ├── collect/               # Polite HTTP collector, canary checks, SerpApi/Travelpayouts/CSV adapters
│   ├── normalise/             # Pure-function normaliser (cell identity, dedup, MAD outlier filter)
│   ├── index/                 # Elementary Jevons, rolling GEKS, TPD WLS, grades, vintages, contributions
│   ├── synthetic/             # 6-scenario Controlled Truth Lab evaluator
│   ├── serve/                 # FastAPI HTTP API + static SPA fallback mount
│   └── tests/                 # Pytest verification suite
└── frontend/
    ├── package.json           # Vite, React 18, TypeScript, ECharts, TanStack, Vitest
    ├── vite.config.ts         # Vite build & local dev proxy configuration
    ├── src/
    │   ├── api/               # Typed API client + offline mock fixtures
    │   ├── components/        # Statistical badges, origin banners, ECharts wrappers, layout
    │   ├── pages/             # 9 official bulletin & lineage audit pages
    │   └── tests/             # Frontend unit & component tests
    └── dist/                  # Production static bundle
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite 5, Tailwind CSS, React Router v6, Apache ECharts (`echarts`), TanStack Table v8, Lucide Icons, `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-mono` |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, NumPy, SciPy, HTTPX, `psycopg[binary]` |
| **Database** | PostgreSQL (Supabase Session Pooler with `airis_real` & `airis_synthetic` schemas) or local SQLite (`real.db` & `synthetic.db`) |
| **Testing** | Pytest (backend), Vitest + Testing Library + jsdom (frontend) |
| **Deployment** | Vercel (Frontend Static/SPA), Render (Backend Web Service), Supabase (Managed PostgreSQL) |

---

## Dashboard Views

| Route | Page | Purpose |
| :--- | :--- | :--- |
| `/` | **Headline Index** | Main GEKS-Jevons series, TPD cross-check, Naive Mean mix-shift comparison, and stratum/series toggles |
| `/movement` | **Why Did It Move?** | Route, stratum, carrier, and cabin contribution breakdown for index changes |
| `/lineage` | **Evidence Trail** | End-to-end quote-level lineage audit from published index value back to `raw_quote` rows |
| `/quality` | **Data Quality** | Worst-of coverage grade (`A`–`D`), cell counts, thin/surrogate/spliced shares, and outlier diagnostics |
| `/vintages` | **Revision History** | Historical vintage snapshots comparing provisional vs. revised index releases |
| `/sensitivity` | **Method Checks** | Side-by-side comparison of GEKS splice variants (Mean, Movement, Window) and TPD |
| `/collection` | **Collection & Rules** | Source health, canary status, HTTP success rates, and `robots.txt` politeness audit log |
| `/truth-lab` | **Synthetic Truth Lab** | 6-scenario controlled simulation benchmarks measuring bias/RMSE against true price paths |
| `/methodology` | **How It Works & Exports** | Econometric formulas, governance rules, and CSV / JSON / SDMX v2 downloads |

---

## REST API Reference

All endpoints are read-only `GET` routes served by [backend/serve/app.py](backend/serve/app.py):

| Endpoint | Description |
| :--- | :--- |
| `GET /health` | Service health, active DB backend (`postgres`/`sqlite`), and DB initialization status |
| `GET /index` | Headline index series (`series_type`, `horizon_days`, `stratum`) with GEKS, TPD, and Naive Mean |
| `GET /index/{index_id}/quality` | Coverage grade breakdown and outlier diagnostics for an index point |
| `GET /index/{index_id}/contributions` | Decomposed route/carrier/cabin/stratum contributions |
| `GET /index/{index_id}/decomposition` | Elementary cell-level price relatives and weights |
| `GET /index/{index_id}/lineage` | Raw-quote lineage trace for auditability |
| `GET /vintages` | Published vintage revision history across release dates |
| `GET /sensitivity` | Splice-method and estimator sensitivity comparison |
| `GET /collection/log` | Politeness and collection run audit logs |
| `GET /sources/status` | Live status of configured fare data sources |
| `GET /synthetic/check` | Controlled Truth Lab scenario verification metrics |
| `GET /export/json` | Full bulletin export in JSON format |
| `GET /export/csv` | Tabular index export in CSV format |
| `GET /export/sdmx` | Machine-readable SDMX v2 statistical export |

---

## Local Development Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & **npm**

### 1. Backend Setup (`backend/`)
```powershell
cd backend
pip install -r requirements.txt
python cli.py bootstrap
python cli.py serve --host 127.0.0.1 --port 8000
```
- `python cli.py bootstrap` initializes both `real` and `synthetic` databases, seeds the 50-route sampling frame, and populates initial benchmark/synthetic runs.
- By default, without `SUPABASE_DB_URL`, it uses local SQLite (`backend/data/real.db` and `backend/data/synthetic.db`).

### 2. Frontend Setup (`frontend/`)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
- In `frontend/.env`, keep `VITE_API_BASE_URL=` blank and `VITE_USE_MOCKS=false`. Vite's dev proxy forwards API requests to `http://localhost:8000`.
- For a single-process production test, run `npm.cmd run build` in `frontend/` and open `http://127.0.0.1:8000` (FastAPI serves `frontend/dist/` directly).

---

## Live & Historical Data Ingestion

API keys must **only** be placed in `backend/.env` or backend host environment variables—never in `frontend/.env`.

- **SerpApi Google Flights (Live Indian Domestic Fares):**
  ```powershell
  # Requires SERPAPI_API_KEY in backend/.env
  python cli.py collect-serpapi --overwrite --max-routes 10
  ```
- **Travelpayouts Aviasales v3 API:**
  ```powershell
  # Requires TRAVELPAYOUTS_TOKEN in backend/.env
  python cli.py collect-travelpayouts --overwrite --max-routes 12
  ```
- **Real Historical Airfare CSV Dataset (No API Key Required):**
  ```powershell
  python cli.py ingest-csv --file "path\to\indian_flights.csv" --overwrite
  ```

---

## Production Deployment

### Backend (Render + Supabase PostgreSQL)
Create a **Web Service** on [Render](https://render.com) connected to this repository:

| Setting | Value |
| :--- | :--- |
| **Root Directory** | `backend` |
| **Runtime** | `Python 3` |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `python cli.py bootstrap && uvicorn serve.app:app --host 0.0.0.0 --port $PORT` |
| **Health Check Path** | `/health` |

**Render Environment Variables:**
- `SUPABASE_DB_URL` — Supabase **Session Pooler** URI (IPv4-compatible, port `5432`)
- `AIRIS_CORS_ORIGINS` — `*` or comma-separated allowed origins (e.g., `https://airis-2026.vercel.app`)
- `SERPAPI_API_KEY` / `TRAVELPAYOUTS_TOKEN` *(optional, for live collection)*

### Frontend (Vercel)
Import the repository into [Vercel](https://vercel.com):

| Setting | Value |
| :--- | :--- |
| **Framework Preset** | `Vite` |
| **Root Directory** | `frontend` |
| **Install Command** | `npm install` |
| **Build Command** | `npm run build` |
| **Output Directory** | `dist` |

**Vercel Environment Variables (Config, not Sensitive):**
```env
VITE_API_BASE_URL=https://airis-2026.onrender.com
VITE_USE_MOCKS=false
```

---

## Verification & Testing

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
