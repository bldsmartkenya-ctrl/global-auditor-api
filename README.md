# Global Auditor API — Gateway + Ops Dashboard Update

## Files to copy into `C:\Users\Bonivee\global-auditor-api`
- `app.py` (wires `install_gateway(app)` and `install_dashboard(app)`)
- `fastapi_gateway.py` (API key + monthly quota enforcement for `/audit/*`)
- `admin_dashboard.py` (protected `/admin/stats` + `/admin/leads/{id}` + `/dashboard`)
- `dashboard.html` (single-page Ops & Revenue UI)
- `requirements.txt` (adds `asyncpg>=0.30.0`)

## Render Environment Variables (Required)
Add these in Render -> `global-auditor-api` -> **Environment**:
1. `DATABASE_URL` — your Postgres connection string (same DB where you ran `schema.sql`)
2. `ADMIN_KEY` — a strong secret password/token you choose for `/dashboard`
3. `NVIDIA_API_KEY` — your NVIDIA NIM API key (get from build.nvidia.com)

## Deploy & Open
1. Copy these 5 files into `C:\Users\Bonivee\global-auditor-api`, commit, and `git push`.
2. Open `https://global-auditor-api.onrender.com/dashboard` and enter your `ADMIN_KEY`.
