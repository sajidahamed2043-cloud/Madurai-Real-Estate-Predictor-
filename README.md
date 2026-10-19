# Madurai Land Price Intelligence

An explainable parcel-level land valuation, fair-price verification, and infrastructure impact simulation system for **Madurai, Tamil Nadu**.

---

## Planned Architecture & Modules

1. **LightGBM Land Price Prediction** — Price per sq.ft prediction across ~18 Madurai localities at the parcel level.
2. **SHAP Explainable Valuation** — Local & global feature attribution explaining why a parcel commands its predicted price.
3. **Fair-Price Checker** — Compares a seller's asking price against model-predicted fair market range.
4. **Infrastructure Impact Simulator** — Counterfactual what-if simulation when government projects are announced or completed.
5. **Govt Development Plan Ingestion** — LLM-assisted document extraction from TN Registration Dept, DTCP, NHAI, and TNRERA, geocoded and linked to nearby Madurai localities.
6. **"Why is the Price Rising?" Module** — Combines SHAP drivers with an announcement timeline.
7. **Interactive Map (Leaflet)** — Spatial visualization with locality growth and price filters.

---

## Prerequisites (Windows 11)

- **Python 3.11+** (tested with Python 3.11–3.13 on Windows)
- **Node.js 18+ & npm** (for the React + Vite + Tailwind frontend)
- **PostgreSQL 15+** *(Optional for initial local run — the backend automatically falls back to local SQLite `dev.db` if `DATABASE_URL` is not set)*

---

## 1. Backend Setup (Windows Command Prompt / PowerShell)

Open **PowerShell** or **Command Prompt** in the `madurai-land-intelligence` root directory:

```powershell
# 1. Create a virtual environment in the project root
python -m venv .venv

# 2. Activate the virtual environment
# In Command Prompt (cmd.exe):
.venv\Scripts\activate
# In PowerShell:
.venv\Scripts\Activate.ps1

# 3. Install pinned backend & ML dependencies
pip install -r backend\requirements.txt
```

### Environment Configuration (`.env`)

Copy `.env.example` to `.env` in the project root (or inside `backend\.env`):

```powershell
copy .env.example .env
```

- **Zero-Config Dev Fallback (SQLite)**: If `DATABASE_URL` is left commented out or unset in `.env`, the backend automatically uses `sqlite:///./dev.db` and logs a startup message indicating SQLite is active.
- **PostgreSQL Setup**:
  1. Open `psql` or pgAdmin and create the database:
     ```sql
     CREATE DATABASE madurai_land;
     ```
  2. Set `DATABASE_URL` in your `.env` file:
     ```ini
     DATABASE_URL=postgresql+psycopg2://postgres:your_password@localhost:5432/madurai_land
     ```
  3. Run Alembic migrations from the `backend` folder:
     ```powershell
     cd backend
     alembic upgrade head
     ```

### Run the FastAPI Backend

From the `backend` directory (with `.venv` activated):

```powershell
cd backend
uvicorn app.main:app --reload
```

- **API Base URL**: `http://localhost:8000`
- **Health Check**: `http://localhost:8000/api/health`
- **Interactive Swagger Docs**: `http://localhost:8000/docs`

---

## 2. Running Tests (`pytest`)

From the `madurai-land-intelligence` root directory (with `.venv` activated):

```powershell
pytest
```

---

## 3. Frontend Setup (React + Vite + Tailwind + Leaflet)

Open a second terminal in the `madurai-land-intelligence` root directory:

```powershell
cd frontend

# Optional: create local .env from .env.example
copy .env.example .env

# Install Node packages
npm install

# Start Vite development server (http://localhost:5173)
npm run dev
```

Open `http://localhost:5173` in your browser to view the **Madurai Land Price Intelligence** dashboard header, live API + Database status badge, and interactive OpenStreetMap Leaflet map centered on Madurai (`9.9252° N, 78.1198° E`, zoom `12`).
