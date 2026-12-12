import asyncio
import json
import os
import re
from typing import List, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# Errors worth retrying or falling back on: rate limit, overload, server errors, retired model
RETRY_CODES = {404, 429, 500, 503, 504}

app = FastAPI(
    title="5-in-1 Global AI Quote, Bill & Contract Auditor API",
    description=(
        "Unified REST API for auditing Construction/Tender BOQs, Auto Mechanic Quotes, "
        "Solar & Battery Proposals, Medical/Dental Bills, and Leases/Contracts."
    ),
    version="1.0.0",
)

from fastapi_gateway import install_gateway
from admin_dashboard import install_dashboard

install_gateway(app)
install_dashboard(app)

PRIMARY_MODEL = "gemini-does-not-exist"
FALLBACK_MODEL = "gemini-3.5-flash-lite"
MAX_INLINE_BYTES = 20 * 1024 * 1024
MAX_HTML_CHARS = 180_000


class AuditRequest(BaseModel):
    text: Optional[str] = Field(default=None, description="Raw quote, bill, or contract text")
    document_urls: List[str] = Field(default_factory=list, description="Public PDF, image, or webpage URLs")
    context_hint: str = Field(default="Auto-detect", description="Optional category/role/goal hint")
    country: str = Field(default="Auto-detect", description="Target country/market for benchmarks")
    currency: str = Field(default="Auto-detect", description="Output ISO currency code")
    gemini_api_key: Optional[str] = Field(default=None, description="Optional user-supplied Gemini API key")


PROMPTS = {
    "construction": (
        "You are a global construction, real estate & tender document parser. "
        "Extract structured JSON with: document_type, issuing_organization, location_and_country, "
        "currency, submission_or_validity_deadline, tax_vat_status, quoted_total, "
        "line_items (description, category, quantity, unit, unit_price, line_total), "
        "risk_flags (list), confidence_score (0.0-1.0)."
    ),
    "mechanic": (
        "You are a global auto mechanic quote & parts markup auditor. "
        "Extract and audit against local market benchmarks in JSON with: vehicle_summary, "
        "detected_country, currency, document_type, quoted_total, fair_target_total, "
        "estimated_extra_markup, potential_switch_savings, line_items (item_name, category, "
        "quoted_price, fair_range_min, fair_range_max, markup_variance, status, cheaper_alternative_note), "
        "risk_flags (list), negotiation_message, confidence_score (0.0-1.0)."
    ),
    "solar": (
        "You are a global solar, battery & tender quote auditor. "
        "Extract and audit in JSON with: document_type, installer_or_issuer, detected_country, "
        "currency, system_specs (system_type, total_pv_kwp, inverter_kva, battery_kwh, battery_chemistry), "
        "quoted_total, tax_vat_status, price_per_watt_pv, battery_price_per_kwh, fair_target_total, "
        "estimated_extra_markup, potential_switch_savings, line_items (item_name, category, brand_model, "
        "quantity, unit_price, line_total, fair_range_min, fair_range_max, status, cheaper_alternative_note), "
        "technical_and_risk_flags (list), negotiation_message, confidence_score (0.0-1.0)."
    ),
    "medical": (
        "You are a global medical, dental & hospital bill auditor. Redact any patient PII/IDs. "
        "Extract and audit in JSON with: document_type, provider_name, detected_country, currency, "
        "service_or_due_date, billed_total, insurance_covered_amount, patient_responsibility, "
        "fair_target_total, estimated_overcharge_or_error_amount, potential_savings, "
        "line_items (item_description, billing_code_if_present, category, quantity, unit_price, "
        "billed_amount, fair_range_min, fair_range_max, status, savings_or_fix_note), "
        "billing_red_flags (list), action_checklist (list), dispute_message, "
        "disclaimer ('Informational billing estimate audit only; not medical, insurance, or legal advice.'), "
        "confidence_score (0.0-1.0)."
    ),
    "lease": (
        "You are a global lease, tenancy & vendor contract red-flag checker. "
        "Extract and audit in JSON with: document_type, detected_country, currency, parties_summary, "
        "term_and_notice_period, financial_summary (recurring_payment, security_deposit_or_retainer, "
        "deposit_refund_terms, hidden_or_extra_fees, total_upfront_commitment, escalation_clause_summary), "
        "flagged_clauses (clause_title, quoted_excerpt, risk_level, category, plain_english_risk, "
        "safer_replacement_wording), missing_protections (list), negotiation_message, "
        "overall_risk_score (1-10), disclaimer ('Informational contract red-flag summary only; not legal advice.'), "
        "confidence_score (0.0-1.0)."
    ),
}


def _strip_html(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:MAX_HTML_CHARS]


async def _fetch_url_part(url: str):
    headers = {"User-Agent": "Mozilla/5.0 (compatible; AuditorAPI/1.0)"}
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "").lower()
        data = resp.content
        if "pdf" in ctype or url.lower().endswith(".pdf"):
            if len(data) > MAX_INLINE_BYTES:
                raise HTTPException(status_code=400, detail="PDF exceeds 20 MB limit")
            return types.Part.from_bytes(data=data, mime_type="application/pdf")
        if any(img in ctype for img in ("image/png", "image/jpeg", "image/webp")):
            mime = ctype.split(";")[0].strip()
            if len(data) > MAX_INLINE_BYTES:
                raise HTTPException(status_code=400, detail="Image exceeds 20 MB limit")
            return types.Part.from_bytes(data=data, mime_type=mime)
        return f"Webpage content from {url}:\n{_strip_html(resp.text)}"


async def _run_audit(domain: str, req: AuditRequest, header_key: Optional[str]) -> dict:
    if not (req.text and req.text.strip()) and not req.document_urls:
        raise HTTPException(status_code=400, detail="Provide 'text' or at least one URL in 'document_urls'.")

    api_key = (header_key or req.gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="Missing GEMINI_API_KEY.")

    parts = [
        f"{PROMPTS[domain]}\nContext Hint: {req.context_hint}\nCountry: {req.country}\nCurrency: {req.currency}\nReturn ONLY valid JSON."
    ]
    if req.text and req.text.strip():
        parts.append(f"Input Text:\n{req.text.strip()}")
    for url in req.document_urls[:5]:
        parts.append(await _fetch_url_part(url))

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(response_mime_type="application/json")

    last_err = None
    for model_name in (PRIMARY_MODEL, PRIMARY_MODEL, FALLBACK_MODEL):
        try:
            resp = await client.aio.models.generate_content(
                model=model_name,
                contents=parts,
                config=config,
            )
            result = json.loads(resp.text)
            result["model_used"] = model_name
            return result
        except Exception as exc:
            last_err = exc
            code = getattr(exc, "code", None)
            msg = str(exc)
            if code in RETRY_CODES or "UNAVAILABLE" in msg or "RESOURCE_EXHAUSTED" in msg:
                await asyncio.sleep(1.5)
                continue
            raise HTTPException(status_code=502, detail=f"Model error: {msg}")

    raise HTTPException(status_code=503, detail=f"Upstream model unavailable: {last_err}")

@app.get("/")
@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return {"status": "ok", "endpoints": ["/audit/construction", "/audit/mechanic", "/audit/solar", "/audit/medical", "/audit/lease"]}


@app.post("/audit/construction")
async def audit_construction(req: AuditRequest, x_gemini_api_key: Optional[str] = Header(default=None)):
    return await _run_audit("construction", req, x_gemini_api_key)


@app.post("/audit/mechanic")
async def audit_mechanic(req: AuditRequest, x_gemini_api_key: Optional[str] = Header(default=None)):
    return await _run_audit("mechanic", req, x_gemini_api_key)


@app.post("/audit/solar")
async def audit_solar(req: AuditRequest, x_gemini_api_key: Optional[str] = Header(default=None)):
    return await _run_audit("solar", req, x_gemini_api_key)


@app.post("/audit/medical")
async def audit_medical(req: AuditRequest, x_gemini_api_key: Optional[str] = Header(default=None)):
    return await _run_audit("medical", req, x_gemini_api_key)


@app.post("/audit/lease")
async def audit_lease(req: AuditRequest, x_gemini_api_key: Optional[str] = Header(default=None)):
    return await _run_audit("lease", req, x_gemini_api_key)
