# MediBridge AI

**Tagline:** *Intelligent Medicine Supply. Connected Healthcare.*

**Public Repository:** [https://github.com/medibridge-ai/medibridge-ai](https://github.com/medibridge-ai/medibridge-ai) *(update remote URL when pushing to your GitHub account)*

---

## 1. Chosen Vertical

**Healthcare Supply Chain & Hospital Pharmacy Operations** — connecting multi-tier healthcare facilities (Tertiary Hospitals, Regional Medical Centers, Community Health Centres, Primary Health Centres, and Government Medical Stores) to eliminate preventable medicine stockouts and expiry-driven wastage.

Core principle:
> *"Medicines should reach the facilities that need them before shortages occur, instead of remaining unused elsewhere."*

---

## 2. Approach and Logic

MediBridge AI combines **transparent mathematical baselines**, **FEFO (First Expiry, First Out) batch accounting**, **Scikit-learn trend adjustment**, and **constraint-validated optimization** instead of opaque black-box predictions:

1. **Predictive Stockout Intelligence (`backend/app/services/analytics.py`)**
   - **Baseline Average Daily Consumption (ADC):** `Total Consumption During Window / Number of Days in Window` (configurable 7–90 days, default 30).
   - **Trend Adjustment:** When at least 7 distinct days of consumption logs exist with variance, Pandas + Scikit-learn `LinearRegression` fits the daily trend slope and blends it gently (`trend_adjustment_weight`, default 0.35) while reporting $R^2$ and methodology notes transparently.
   - **Days of Inventory:** `Usable Non-Expired Stock / Effective ADC`.
   - **Lead-Time Risk:** `Projected Stock After Lead Time = Usable Stock + Confirmed Incoming Supply − (Effective ADC × Lead Time)`. Flags shortages whenever projected inventory drops below `safety_stock`.
   - **Honest Insufficient Data Handling:** Medicines with zero consumption or missing logs report `"Insufficient Data"` / `"No Consumption"` instead of fabricating stockout dates.

2. **FEFO Batch Expiry Intelligence**
   - Evaluates batches strictly in ascending `expiry_date` order (`FEFO`), allocating expected facility consumption (`ADC × Days Until Expiry`) sequentially across batches so demand is **never double-counted**.
   - Expired batches are quarantined and **never** eligible for inter-facility transfer.

3. **Smart Resource Redistribution Engine**
   - **Step 1–2:** Identifies recipient facilities facing shortages or safety-stock deficits over `Lead Time + Review Period`.
   - **Step 3–4:** Identifies donor facilities holding genuine surplus above their own `ADC × (Lead Time + Review Period) + Safety Stock`.
   - **Step 5–6:** Evaluates route distance, transit hours, max transport capacity, cold-chain compatibility, and arrival shelf life (`Days Until Expiry − Transit Days ≥ min_arrival_shelf_life_days`), ranking opportunities by shortage urgency, expiry rescue potential, and transit efficiency.
   - **Governance:** Suggested transfers never mutate inventory automatically. Only an authorized `Approved` → `Completed` workflow moves stock.

4. **Intelligent Procurement Planning**
   - `Target Inventory = Forecast Demand (Lead Time + Review Period) + Safety Stock`
   - `Recommended Order = max(0, Target Inventory − Usable Stock − Confirmed Incoming Supply)`
   - Explicitly **excludes** unapproved (`Suggested` / `Pending Approval`) transfer proposals from incoming supply.

5. **Grounded AI Decision Intelligence (`backend/app/services/ai_insights.py`)**
   - Produces structured 7-part explanations (*What was detected, Why it happened, Affected facilities, Supporting evidence, Recommended action, Expected impact, Assumptions & limitations*) and powers an interactive Q&A assistant strictly grounded in live SQLite analytics (with optional OpenAI-compatible summarization via `OPTIONAL_LLM_API_KEY`).

---

## 3. How the Solution Works

### Architecture
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS (with CSS variables for Light/Dark themes and an 8px spacing grid), Recharts, Lucide React, semantic HTML5 landmarks, and `prefers-reduced-motion` support.
- **Backend (`backend/`)**: FastAPI, Pydantic v2, SQLAlchemy 2.0 ORM, Pandas, NumPy, Scikit-learn, PBKDF2-HMAC-SHA256 password hashing, HMAC-SHA256 JWT tokens, and backend-enforced RBAC across 4 roles (`System Administrator`, `Facility Administrator`, `Supply Chain Manager`, `Inventory Operator`).
- **Database**: Self-contained SQLite (`medibridge.db`) with environment-configured `DATABASE_URL` for seamless migration to PostgreSQL.

### Implemented Modules
1. **Overview Dashboard**: 8 live KPIs, Inventory Health Donut, 7/30/90-day Consumption Trends, Shortage Depletion Curve, Expiry Buckets (`0-7`, `8-15`, `16-30`, `31-60`, `>60` days), Facility Comparison, Recent Activity feed, and facility/date filters.
2. **Inventory Management**: Multi-criteria search & filters, Medicine catalog creation, Batch editing with confirmation dialogs, FEFO dispensing (`Dispense`), Incoming stock intake, and batch/consumption detail views.
3. **Stockout Predictions**: Configurable forecasting windows & risk thresholds, interactive depletion curve, and transparent methodology notes.
4. **Expiry Intelligence**: FEFO batch exposure breakdown, wastage valuation, and action recommendations.
5. **Smart Redistribution**: Logical facility relationship network diagram, ranked recommendation cards, quantity adjustment with validation, and full `Pending Approval → Approved → In Transit → Completed / Rejected / Cancelled` lifecycle.
6. **Procurement Planning**: Live reorder recommendations, PO creation/approval/receiving, and CSV export.
7. **AI Insights**: Structured explainability cards + interactive Q&A assistant.
8. **Healthcare Facilities**: 5 interconnected facilities with per-facility telemetry detail pages.
9. **Reports & Analytics**: Category valuation vs wastage charts and one-click CSV exports.
10. **Settings**: Configurable forecasting thresholds, Light/Dark theme switcher, System Admin user management, and `Reset DEMO DATA` control.

### Pre-Seeded DEMO DATA Scenario
Every seeded record is clearly labeled **DEMO DATA** across 5 facilities and 15 medicines, including:
- **Facility A (Metro General Hospital):** Medicine X = `5 units` (~4.0 days remaining at 1.25/day), Medicine Y = `80 units`, Medicine Z = `20 units`.
- **Facility B (Northside Regional Medical Center):** Medicine X = `100 units` (including Batch `MX-B2026-01` with 45 units expiring in 18 days → 27 units at expiry risk), Medicine Y = `10 units`, Medicine Z = `15 units`.
- **Facility C (Eastview Community Health Centre):** Medicine X = `20 units`, Medicine Y = `15 units`, Medicine Z = `120 units`.
- The analytics engine automatically detects Facility A's 4-day Medicine X risk, Facility B's expiring Medicine X surplus, and ranks a feasible **Facility B → Facility A** redistribution transfer.

### Demo Accounts (RBAC)
| Role | Username | Password | Scope |
|---|---|---|---|
| System Administrator | `admin` | `Admin@123` | Full network, settings & users |
| Supply Chain Manager | `supply_mgr` | `Supply@123` | Cross-facility approvals & POs |
| Facility Administrator | `fac_admin_a` | `Facility@123` | Facility A scoped operations |
| Inventory Operator | `operator_a` | `Operator@123` | Facility A stock & consumption |

---

## 4. Assumptions Made

1. **Simulated Clinical Data:** All seeded inventories, historical 60-day consumption logs, supplier lead times, and transport durations are simulated **DEMO DATA** for demonstration.
2. **Logical Network Topology:** Inter-facility distances and transit hours are stored explicitly in `facility_routes` rather than inventing synthetic latitude/longitude coordinates.
3. **FEFO Dispensing:** Facility staff dispense non-expired batches in First-Expiry-First-Out order.
4. **Cold-Chain & Shelf-Life Constraints:** Transfers require `days_until_expiry - ceil(transit_hours / 24) >= min_arrival_shelf_life_days` (default 7 days) and cold-chain route support when `requires_cold_chain` is true.
5. **Independent Security Context:** Before production deployment, set a strong `SECRET_KEY`, configure `CORS_ORIGINS`, and point `DATABASE_URL` to a managed PostgreSQL instance.

---

## 5. Local Setup & Verification

### Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run backend automated tests:
```bash
cd backend
.venv/Scripts/pytest -v
```

### Frontend (React + Vite)
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
Open `http://localhost:5173`. (Vite dev server proxies `/api` requests to `http://127.0.0.1:8000`.)

---

## 6. Deployment Guide

- **Frontend (Vercel):**
  1. Import the repository into Vercel with Root Directory set to `frontend`.
  2. Build Command: `npm run build` | Output Directory: `dist`.
  3. Set environment variable `VITE_API_BASE_URL=https://your-backend-domain.com`.
  4. `frontend/vercel.json` is preconfigured for SPA routing.

- **Backend (Render / Railway / Fly.io / Docker):**
  1. Deploy `backend/` using `backend/Dockerfile` or `backend/Procfile`.
  2. Configure `DATABASE_URL` (e.g. `postgresql+psycopg2://...` for production), `SECRET_KEY`, and `CORS_ORIGINS=https://your-vercel-app.vercel.app`.
#   M e d i B r i d g e - A I  
 