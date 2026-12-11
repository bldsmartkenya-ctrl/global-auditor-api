"""
Operations & Revenue Dashboard for Global AI Document Auditor.

Mounts:
  - GET  /dashboard               -> Single-page admin UI (prompts for ADMIN_KEY)
  - GET  /admin/stats             -> Aggregated KPIs + recent rows from Postgres
  - PATCH /admin/leads/{lead_id}  -> Update lead status (new | drafted | posted | closed | ignored)
"""
import hmac
import os
from pathlib import Path

import asyncpg
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

_pool = None
DASHBOARD_HTML_PATH = Path(__file__).parent / "dashboard.html"


async def _get_pool():
    global _pool
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL env var is not configured.")
    if _pool is None:
        _pool = await asyncpg.create_pool(db_url, min_size=1, max_size=5)
    return _pool


def _require_admin(x_admin_key: str | None):
    expected = os.environ.get("ADMIN_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="ADMIN_KEY env var is not configured on Render.")
    if not x_admin_key or not hmac.compare_digest(x_admin_key.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid or missing x-admin-key header.")


class LeadStatusUpdate(BaseModel):
    status: str


def install_dashboard(app: FastAPI) -> None:
    @app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
    async def serve_dashboard():
        if not DASHBOARD_HTML_PATH.exists():
            raise HTTPException(status_code=404, detail="dashboard.html missing.")
        return HTMLResponse(DASHBOARD_HTML_PATH.read_text(encoding="utf-8"))

    @app.get("/admin/stats", include_in_schema=False)
    async def admin_stats(x_admin_key: str | None = Header(default=None)):
        _require_admin(x_admin_key)
        pool = await _get_pool()

        kpis = await pool.fetchrow(
            """
            SELECT
              (SELECT coalesce(sum(gross_usd), 0) FROM sales) AS revenue_all_usd,
              (SELECT coalesce(sum(gross_usd), 0) FROM sales WHERE created_at >= now() - interval '30 days') AS revenue_30d_usd,
              (SELECT count(*) FROM sales) AS sales_count,
              (SELECT count(*) FROM audits) AS audits_total,
              (SELECT count(*) FROM audits WHERE ok = true) AS audits_ok,
              (SELECT count(*) FROM audits WHERE created_at >= now() - interval '7 days') AS audits_7d,
              (SELECT count(*) FROM api_keys WHERE active = true) AS active_keys,
              (SELECT count(*) FROM api_usage WHERE created_at >= date_trunc('month', now()) AND status < 500) AS api_calls_month,
              (SELECT count(*) FROM leads WHERE status = 'new') AS leads_new,
              (SELECT count(*) FROM leads) AS leads_total,
              (SELECT count(*) FROM wa_messages) AS wa_messages_total,
              (SELECT count(*) FROM feedback) AS feedback_count,
              (SELECT count(*) FROM price_points) AS price_points_count
            """
        )

        latest_health = await pool.fetchrow(
            "SELECT checked_at, healthy, health_ok, audit_ok, detail FROM health_checks ORDER BY checked_at DESC LIMIT 1"
        )

        by_niche = await pool.fetch(
            """
            SELECT coalesce(niche, 'unknown') AS niche,
                   count(*) AS total,
                   count(*) FILTER (WHERE ok) AS ok_count,
                   round(avg(flags)::numeric, 1) AS avg_flags
            FROM audits
            GROUP BY 1
            ORDER BY total DESC
            LIMIT 10
            """
        )

        by_channel = await pool.fetch(
            """
            SELECT coalesce(channel, 'direct') AS channel,
                   count(*) AS total
            FROM audits
            GROUP BY 1
            ORDER BY total DESC
            LIMIT 10
            """
        )

        recent_audits = await pool.fetch(
            """
            SELECT a.id, a.created_at, a.channel, a.niche, a.country, a.currency,
                   a.quoted_total, a.fair_target_total, a.flags, a.ok, a.contact,
                   f.rating AS feedback_rating, f.note AS feedback_note
            FROM audits a
            LEFT JOIN LATERAL (
              SELECT rating, note FROM feedback WHERE audit_id = a.id ORDER BY created_at DESC LIMIT 1
            ) f ON true
            ORDER BY a.created_at DESC
            LIMIT 40
            """
        )

        recent_leads = await pool.fetch(
            """
            SELECT id, source, post_url, post_title, niche, country, currency, status, created_at
            FROM leads
            ORDER BY created_at DESC
            LIMIT 40
            """
        )

        recent_sales = await pool.fetch(
            """
            SELECT sale_id, email, product_name, gross_usd, plan, created_at
            FROM sales
            ORDER BY created_at DESC
            LIMIT 30
            """
        )

        api_keys_usage = await pool.fetch(
            """
            SELECT k.id, k.email, k.plan, k.monthly_quota, k.active, k.created_at,
                   count(u.id) FILTER (WHERE u.created_at >= date_trunc('month', now()) AND u.status < 500) AS used_month
            FROM api_keys k
            LEFT JOIN api_usage u ON u.api_key_id = k.id
            GROUP BY k.id
            ORDER BY k.created_at DESC
            LIMIT 40
            """
        )

        health_history = await pool.fetch(
            """
            SELECT checked_at, healthy, health_ok, audit_ok, detail
            FROM health_checks
            ORDER BY checked_at DESC
            LIMIT 20
            """
        )

        def rows_to_list(records):
            out = []
            for r in records:
                d = dict(r)
                for k, v in d.items():
                    if hasattr(v, "isoformat"):
                        d[k] = v.isoformat()
                    elif isinstance(v, (bytes, bytearray)):
                        d[k] = v.decode("utf-8", errors="ignore")
                    elif v is not None and type(v).__name__ == "Decimal":
                        d[k] = float(v)
                out.append(d)
            return out

        kpis_dict = rows_to_list([kpis])[0] if kpis else {}
        health_dict = rows_to_list([latest_health])[0] if latest_health else None

        return {
            "kpis": kpis_dict,
            "latest_health": health_dict,
            "by_niche": rows_to_list(by_niche),
            "by_channel": rows_to_list(by_channel),
            "recent_audits": rows_to_list(recent_audits),
            "recent_leads": rows_to_list(recent_leads),
            "recent_sales": rows_to_list(recent_sales),
            "api_keys": rows_to_list(api_keys_usage),
            "health_history": rows_to_list(health_history),
        }

    @app.patch("/admin/leads/{lead_id}", include_in_schema=False)
    async def update_lead_status(
        lead_id: int,
        payload: LeadStatusUpdate,
        x_admin_key: str | None = Header(default=None),
    ):
        _require_admin(x_admin_key)
        allowed = {"new", "drafted", "posted", "closed", "ignored"}
        status = payload.status.strip().lower()
        if status not in allowed:
            raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed)}")
        pool = await _get_pool()
        res = await pool.execute("UPDATE leads SET status = $1 WHERE id = $2", status, lead_id)
        if res == "UPDATE 0":
            raise HTTPException(status_code=404, detail="Lead not found")
        return {"ok": True, "id": lead_id, "status": status}
