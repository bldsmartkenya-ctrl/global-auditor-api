import hashlib
import hmac
import json
import os
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import RedirectResponse

router = APIRouter()

PAID_STATUSES = {"active", "trialing"}


def _paddle_env() -> str:
    env = os.environ.get("PADDLE_ENV", "")
    if env != "live":
        raise HTTPException(status_code=500, detail="PADDLE_ENV must be set to live")
    return env


def _verify_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    parts = dict(
        item.split("=", 1)
        for item in signature_header.split(";")
        if "=" in item
    )
    ts = parts.get("ts")
    h1 = parts.get("h1")
    if not ts or not h1:
        return False
    signed_payload = f"{ts}:".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, h1)


def _supabase_headers() -> dict[str, str]:
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_SECRET_KEY") or ""
    if not key:
        raise RuntimeError("Missing SUPABASE_SERVICE_ROLE_KEY")
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }


async def _upsert_supabase(table: str, row: dict[str, Any], on_conflict: str) -> None:
    base_url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    if not base_url:
        raise RuntimeError("Missing SUPABASE_URL")
    url = f"{base_url}/rest/v1/{table}?on_conflict={on_conflict}"
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(url, headers=_supabase_headers(), json=row)
        resp.raise_for_status()


def has_paid_access(status: str | None) -> bool:
    return status in PAID_STATUSES


@router.post("/webhooks/paddle")
async def paddle_webhook(
    request: Request,
    paddle_signature: str | None = Header(default=None, alias="Paddle-Signature"),
) -> dict[str, Any]:
    _paddle_env()
    secret = os.environ.get("PADDLE_WEBHOOK_SECRET", "")
    if not secret or not paddle_signature:
        raise HTTPException(status_code=400, detail="Missing webhook secret or signature")

    raw_body = await request.body()
    if not _verify_signature(raw_body, paddle_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid Paddle webhook signature")

    event = json.loads(raw_body.decode("utf-8"))
    event_type = event.get("event_type", "")
    data = event.get("data") or {}

    try:
        if event_type in ("customer.created", "customer.updated"):
            customer_id = data.get("id")
            if customer_id:
                await _upsert_supabase(
                    "customers",
                    {
                        "customer_id": customer_id,
                        "email": data.get("email") or "",
                        "updated_at": "now()",
                    },
                    "customer_id",
                )

        elif event_type in (
            "subscription.created",
            "subscription.updated",
            "subscription.canceled",
        ):
            sub_id = data.get("id")
            customer_id = data.get("customer_id")
            items = data.get("items") or []
            first_price = (items[0].get("price") if items else {}) or {}
            scheduled = data.get("scheduled_change") or {}
            if sub_id and customer_id:
                await _upsert_supabase(
                    "customers",
                    {"customer_id": customer_id, "email": "", "updated_at": "now()"},
                    "customer_id",
                )
                await _upsert_supabase(
                    "subscriptions",
                    {
                        "subscription_id": sub_id,
                        "customer_id": customer_id,
                        "status": data.get("status") or "",
                        "price_id": first_price.get("id") or "",
                        "product_id": first_price.get("product_id") or "",
                        "scheduled_change_action": scheduled.get("action"),
                        "scheduled_change_at": scheduled.get("effective_at"),
                        "updated_at": "now()",
                    },
                    "subscription_id",
                )

        elif event_type == "transaction.completed":
            txn_id = data.get("id")
            customer_id = data.get("customer_id")
            if txn_id:
                if customer_id:
                    await _upsert_supabase(
                        "customers",
                        {"customer_id": customer_id, "email": "", "updated_at": "now()"},
                        "customer_id",
                    )
                await _upsert_supabase(
                    "paddle_transactions",
                    {
                        "transaction_id": txn_id,
                        "customer_id": customer_id,
                        "subscription_id": data.get("subscription_id"),
                        "status": data.get("status") or "completed",
                    },
                    "transaction_id",
                )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Webhook persistence failed: {exc}")

    return {"received": True, "event_type": event_type}


@router.get("/account/billing-portal")
async def billing_portal(customer_id: str | None = None) -> RedirectResponse:
    _paddle_env()
    api_key = os.environ.get("PADDLE_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=500, detail="Missing PADDLE_API_KEY")
    # Replace with server-side session lookup for the authenticated user.
    if not customer_id:
        raise HTTPException(status_code=401, detail="Authentication required")

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"https://api.paddle.com/customers/{customer_id}/portal-sessions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={},
        )
        resp.raise_for_status()
        url = (
            (resp.json().get("data") or {})
            .get("urls", {})
            .get("general", {})
            .get("overview")
        )
    if not url:
        raise HTTPException(status_code=502, detail="Portal URL unavailable")
    return RedirectResponse(url=url, status_code=302, headers={"Cache-Control": "no-store"})
