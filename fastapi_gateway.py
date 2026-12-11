"""
Drop-in API-key + quota + usage gateway for the Render FastAPI auditor service.

Setup:
  1. pip install asyncpg   (add to requirements.txt)
  2. Set env var DATABASE_URL (same Postgres the n8n workflows use; run schema.sql first)
  3. In your main.py, after `app = FastAPI(...)`:
         from fastapi_gateway import install_gateway
         install_gateway(app)

Protects every path starting with /audit. /health and /docs stay public.
Keys are checked by SHA-256 hash; raw keys are never stored.
"""
import hashlib
import os

import asyncpg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

PROTECTED_PREFIXES = ("/audit",)
_pool = None


async def _get_pool():
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=5)
    return _pool


def install_gateway(app: FastAPI) -> None:
    @app.middleware("http")
    async def gateway(request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or not path.startswith(PROTECTED_PREFIXES):
            return await call_next(request)

        raw_key = request.headers.get("x-api-key", "").strip()
        if not raw_key:
            return JSONResponse({"detail": "Missing x-api-key header"}, status_code=401)
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

        try:
            pool = await _get_pool()
            row = await pool.fetchrow(
                "SELECT id, plan, monthly_quota FROM api_keys WHERE key_hash = $1 AND active",
                key_hash,
            )
            if row is None:
                return JSONResponse({"detail": "Invalid or inactive API key"}, status_code=401)

            remaining = None
            if row["monthly_quota"] is not None:
                used = await pool.fetchval(
                    "SELECT count(*) FROM api_usage WHERE api_key_id = $1 "
                    "AND created_at >= date_trunc('month', now()) AND status < 500",
                    row["id"],
                )
                if used >= row["monthly_quota"]:
                    return JSONResponse(
                        {"detail": "Monthly quota reached. Upgrade your plan to continue."},
                        status_code=429,
                    )
                remaining = row["monthly_quota"] - used - 1
        except Exception:
            # Fail closed: never serve unmetered traffic if the key store is down
            return JSONResponse({"detail": "Auth service unavailable, try again shortly"}, status_code=503)

        response = await call_next(request)
        if remaining is not None:
            response.headers["X-Quota-Remaining"] = str(max(remaining, 0))
        try:
            await pool.execute(
                "INSERT INTO api_usage (api_key_id, endpoint, status) VALUES ($1, $2, $3)",
                row["id"], path, response.status_code,
            )
        except Exception:
            pass  # usage logging must never break a successful audit
        return response
