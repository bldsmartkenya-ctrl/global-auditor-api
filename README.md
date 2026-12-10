# 5-in-1 Global AI Quote, Bill & Contract Auditor (FastAPI)

Unified REST API exposing all 5 auditors for **RapidAPI**, **Zyla API Hub**, or your own websites (`garismart.pages.dev`, BuildSmart).

## Endpoints
- `GET /health` — Health check
- `POST /audit/construction` — Construction quotes, BOQs & tenders
- `POST /audit/mechanic` — Auto mechanic quotes & parts markup
- `POST /audit/solar` — Solar, battery & tender quotes
- `POST /audit/medical` — Medical, dental & hospital bills
- `POST /audit/lease` — Leases, tenancy & vendor contracts

## Deploy in 2 Minutes (Render)
1. Push these 4 files to a **Private** GitHub repo (e.g., `global-auditor-api`).
2. In Render -> **New + -> Blueprint** (or Web Service) -> connect your repo.
3. Add `GEMINI_API_KEY` under **Environment**.
4. Copy your live `https://...onrender.com` URL and paste it into **RapidAPI** and **Zyla API Hub** (pricing: Free 10/mo, `$19/mo` Pro, `$79/mo` Ultra).
