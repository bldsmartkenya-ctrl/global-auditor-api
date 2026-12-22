"""
MCP server wrapping the Global Auditor API endpoints.

Exposes each audit niche, benchmarks, lead capture, and external audit
logging as MCP tools so AI agents can discover and call them natively.

Transports:
  - stdio      : mcp_server.py run locally by a machine client (stdio_server)
  - Streamable HTTP : exposed on Render at /mcp for remote machine clients

Access control:
  - Every /audit/* tool requires the requesting agent to have paid 0.1
    testnet USDC (Base Sepolia) to the API wallet (cdp_gate.has_paid),
    identified via the `agent_wallet` parameter.
  - `x_api_key` is accepted and forwarded for interface compatibility with
    the REST API gateway; the REST layer enforces x-api-key separately.
  - All tool outputs are JWS-ES256 signed (jws_signer.sign_payload_optional)
    and returned with a `signature` field so clients can prove authenticity.
"""
import os
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from app import (
    AuditRequest,
    ExternalAuditLogRequest,
    SaveLeadRequest,
    SiteLiveAuditRequest,
    audit_construction,
    audit_lease,
    audit_medical,
    audit_mechanic,
    audit_solar,
    app,
    get_benchmark,
    list_benchmarks,
    log_external_audit,
    save_lead,
)
from jws_signer import sign_payload_optional
from cdp_gate import has_paid

# httpx is used only by check_price to read from Supabase (read-only).
import httpx  # noqa: E402  (imported late to keep stdlib imports grouped)

mcp = MCPServer(
    name="global-auditor-api",
    instructions=(
        "Global AI Auditor API. Audit construction, mechanic, solar, "
        "medical, and lease documents plus Kenya price benchmarks. All "
        "/audit/* tools require the requesting agent to have paid 0.1 "
        "testnet USDC (Base Sepolia) to the API wallet; pass the agent's "
        "wallet address as `agent_wallet`. Responses include a JWS-ES256 "
        "`signature` field verifiable with the service public key."
    ),
)


def _signed(result: Any) -> Any:
    """Attach a JWS signature to a tool result when the key is configured."""
    if isinstance(result, dict):
        result = dict(result)
        try:
            result["signature"] = sign_payload_optional(result)
        except Exception:
            result["signature"] = None
    return result


def _require_payment(agent_wallet: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return an error dict if the agent has not paid; None if cleared."""
    if not agent_wallet:
        return {
            "error": "payment_required",
            "message": "Provide `agent_wallet` and send 0.1 testnet USDC "
            "(Base Sepolia) to the API wallet before calling paid audit tools.",
        }
    if not has_paid(agent_wallet):
        return {
            "error": "payment_required",
            "message": "0.1 testnet USDC not received from this wallet on "
            "Base Sepolia. Send funds to the API wallet and retry.",
        }
    return None


@mcp.tool(name="audit_construction", description="Audit a construction quote / tender BOQ")
async def mcp_audit_construction(
    text: Optional[str] = None,
    document_urls: Optional[List[str]] = None,
    context_hint: str = "Auto-detect",
    country: str = "Kenya",
    currency: str = "KES",
    gemini_api_key: Optional[str] = None,
    x_api_key: Optional[str] = None,
    agent_wallet: Optional[str] = None,
) -> Dict[str, Any]:
    blocked = _require_payment(agent_wallet)
    if blocked:
        return _signed(blocked)
    req = AuditRequest(
        text=text,
        document_urls=document_urls or [],
        context_hint=context_hint,
        country=country,
        currency=currency,
        gemini_api_key=gemini_api_key,
    )
    result = await audit_construction(req, x_nvidia_api_key=gemini_api_key)
    return _signed(result)


@mcp.tool(name="audit_mechanic", description="Audit an auto mechanic quote / parts markup")
async def mcp_audit_mechanic(
    text: Optional[str] = None,
    document_urls: Optional[List[str]] = None,
    context_hint: str = "Auto-detect",
    country: str = "Kenya",
    currency: str = "KES",
    gemini_api_key: Optional[str] = None,
    x_api_key: Optional[str] = None,
    agent_wallet: Optional[str] = None,
) -> Dict[str, Any]:
    blocked = _require_payment(agent_wallet)
    if blocked:
        return _signed(blocked)
    req = AuditRequest(
        text=text,
        document_urls=document_urls or [],
        context_hint=context_hint,
        country=country,
        currency=currency,
        gemini_api_key=gemini_api_key,
    )
    result = await audit_mechanic(req, x_nvidia_api_key=gemini_api_key)
    return _signed(result)


@mcp.tool(name="audit_solar", description="Audit a solar / battery / tender quote")
async def mcp_audit_solar(
    text: Optional[str] = None,
    document_urls: Optional[List[str]] = None,
    context_hint: str = "Auto-detect",
    country: str = "Kenya",
    currency: str = "KES",
    gemini_api_key: Optional[str] = None,
    x_api_key: Optional[str] = None,
    agent_wallet: Optional[str] = None,
) -> Dict[str, Any]:
    blocked = _require_payment(agent_wallet)
    if blocked:
        return _signed(blocked)
    req = AuditRequest(
        text=text,
        document_urls=document_urls or [],
        context_hint=context_hint,
        country=country,
        currency=currency,
        gemini_api_key=gemini_api_key,
    )
    result = await audit_solar(req, x_nvidia_api_key=gemini_api_key)
    return _signed(result)


@mcp.tool(name="audit_medical", description="Audit a medical / dental / hospital bill")
async def mcp_audit_medical(
    text: Optional[str] = None,
    document_urls: Optional[List[str]] = None,
    context_hint: str = "Auto-detect",
    country: str = "Kenya",
    currency: str = "KES",
    gemini_api_key: Optional[str] = None,
    x_api_key: Optional[str] = None,
    agent_wallet: Optional[str] = None,
) -> Dict[str, Any]:
    blocked = _require_payment(agent_wallet)
    if blocked:
        return _signed(blocked)
    req = AuditRequest(
        text=text,
        document_urls=document_urls or [],
        context_hint=context_hint,
        country=country,
        currency=currency,
        gemini_api_key=gemini_api_key,
    )
    result = await audit_medical(req, x_nvidia_api_key=gemini_api_key)
    return _signed(result)


@mcp.tool(name="audit_lease", description="Audit a lease / tenancy / vendor contract")
async def mcp_audit_lease(
    text: Optional[str] = None,
    document_urls: Optional[List[str]] = None,
    context_hint: str = "Auto-detect",
    country: str = "Kenya",
    currency: str = "KES",
    gemini_api_key: Optional[str] = None,
    x_api_key: Optional[str] = None,
    agent_wallet: Optional[str] = None,
) -> Dict[str, Any]:
    blocked = _require_payment(agent_wallet)
    if blocked:
        return _signed(blocked)
    req = AuditRequest(
        text=text,
        document_urls=document_urls or [],
        context_hint=context_hint,
        country=country,
        currency=currency,
        gemini_api_key=gemini_api_key,
    )
    result = await audit_lease(req, x_nvidia_api_key=gemini_api_key)
    return _signed(result)


@mcp.tool(name="list_benchmarks", description="List available benchmark niches (construction, mechanic, solar, medical, lease, land, freight)")
async def mcp_list_benchmarks() -> Dict[str, Any]:
    result = await list_benchmarks()
    return _signed(result)


@mcp.tool(name="get_benchmark", description="Get benchmarks for a specific niche")
async def mcp_get_benchmark(niche: str = "construction") -> Dict[str, Any]:
    result = await get_benchmark(niche)
    return _signed(result)


@mcp.tool(name="save_lead", description="Capture a lead (email or WhatsApp required)")
async def mcp_save_lead(
    email: Optional[str] = None,
    whatsapp: Optional[str] = None,
    site: str = "buildsmart-kenya",
    niche: str = "construction",
    country: str = "Kenya",
    currency: str = "KES",
    text: Optional[str] = None,
) -> Dict[str, Any]:
    req = SaveLeadRequest(
        email=email,
        whatsapp=whatsapp,
        site=site,
        niche=niche,
        country=country,
        currency=currency,
        text=text,
    )
    result = await save_lead(req)
    return _signed(result)


@mcp.tool(name="log_external_audit", description="Log an external audit result from a partner portal")
async def mcp_log_external_audit(
    site: Optional[str] = None,
    source_site: Optional[str] = None,
    niche: str = "construction",
    country: str = "Kenya",
    currency: str = "KES",
    county: Optional[str] = None,
    document_type: Optional[str] = None,
    email: Optional[str] = None,
    whatsapp: Optional[str] = None,
    contact: Optional[str] = None,
    text: Optional[str] = None,
    quoted_total: Optional[float] = None,
    fair_total: Optional[float] = None,
    flags: Optional[List[Any]] = None,
    ok: bool = True,
    raw: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    req = ExternalAuditLogRequest(
        site=site,
        source_site=source_site,
        niche=niche,
        country=country,
        currency=currency,
        county=county,
        document_type=document_type,
        email=email,
        whatsapp=whatsapp,
        contact=contact,
        text=text,
        quoted_total=quoted_total,
        fair_total=fair_total,
        flags=flags,
        ok=ok,
        raw=raw or {},
    )
    result = await log_external_audit(req)
    return _signed(result)


def _require_api_key(x_api_key: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return an error dict if x_api_key is missing or wrong; None if cleared.

    The expected key is read from the X_API_KEY environment variable (set on
    the Render service). No key is ever logged or returned in results.
    """
    expected = os.getenv("X_API_KEY", "").strip()
    if not expected:
        return {
            "error": "config_error",
            "message": "MCP API key is not configured on the server.",
        }
    if not x_api_key or x_api_key.strip() != expected:
        return {
            "error": "api_key_required",
            "message": "Provide a valid `x_api_key` to call this tool.",
        }
    return None


async def _supabase_price_lookup(item: str, unit: str, county: str) -> Dict[str, Any]:
    """Read-only lookup of a single price row from Supabase `prices` table.

    Returns the most recent matching row. Never invents a price: if no row
    exists, returns status "unknown".
    """
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        return {
            "price_kes": None,
            "source": None,
            "date_checked": None,
            "status": "unknown",
            "reason": "Supabase not configured on the server.",
        }

    # Staleness threshold: a price older than 30 days is "stale".
    from datetime import date, timedelta
    cutoff = (date.today() - timedelta(days=30)).isoformat()

    # Read-only SELECT on the prices table, most recent row first.
    filter_q = (
        f"item=eq.{item}&unit=eq.{unit}&county=eq.{county}"
        f"&select=price_kes,source,date_checked"
        f"&order=date_checked.desc&limit=1"
    )
    url = f"{supabase_url}/rest/v1/prices?{filter_q}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Accept": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return {
                "price_kes": None,
                "source": None,
                "date_checked": None,
                "status": "unknown",
                "reason": f"Supabase lookup failed (HTTP {resp.status_code}).",
            }
        rows = resp.json()
    except Exception as exc:  # network / config error -> never invent a price
        return {
            "price_kes": None,
            "source": None,
            "date_checked": None,
            "status": "unknown",
            "reason": f"Supabase lookup error: {exc}",
        }

    if not rows:
        return {
            "price_kes": None,
            "source": None,
            "date_checked": None,
            "status": "unknown",
            "reason": "No price found for this item/unit/county.",
        }

    row = rows[0]
    price_kes = row.get("price_kes")
    source = row.get("source")
    date_checked = row.get("date_checked")

    if price_kes is None or date_checked is None:
        return {
            "price_kes": None,
            "source": source,
            "date_checked": date_checked,
            "status": "unknown",
            "reason": "Price row is incomplete.",
        }

    status: str = "ok"
    try:
        checked = date.fromisoformat(str(date_checked))
        if checked < date.fromisoformat(cutoff):
            status = "stale"
    except Exception:
        status = "unknown"

    return {
        "price_kes": float(price_kes),
        "source": source,
        "date_checked": date_checked,
        "status": status,
    }


@mcp.tool(name="check_price", description="Look up a benchmark price for an item/unit/county from the Supabase prices table (read-only). Requires a valid x_api_key.")
async def mcp_check_price(
    item: str,
    unit: str,
    county: str = "Nairobi",
    x_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Check a benchmark price (read-only from Supabase `prices` table).

    Requires `x_api_key` matching the server's X_API_KEY env var.
    Returns price_kes, source, date_checked, and status (ok/stale/unknown).
    Never invents a price: returns status "unknown" when no row matches.
    """
    blocked = _require_api_key(x_api_key)
    if blocked:
        return _signed(blocked)
    result = await _supabase_price_lookup(item, unit, county)
    return _signed(result)


def main():
    """Entry point: run the MCP server over stdio (local clients)."""
    import asyncio
    asyncio.run(mcp.run_stdio_async())


if __name__ == "__main__":
    main()
