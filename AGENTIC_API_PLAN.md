$0 AGENTIC API-AS-A-SERVICE — RESEARCH FINDINGS & TECHNICAL ARCHITECTURE
=======================================================================
Target repo: /workspaces/global-auditor-api  (deployed: global-auditor-api.onrender.com)
Status: Research + architecture only. NO production code written yet.
Rule: Zero upfront capital. Testnet only. No mainnet USDC, no paid tiers.

------------------------------------------------------------
1. CONFIRMATION
------------------------------------------------------------
$0 Agentic Protocol Active. Web 2.0 ignored. Researching MCP, CDP Sandbox, and JWS. Awaiting architecture draft.

------------------------------------------------------------
2. TARGET SERVICE MAP (from live app.py, /workspaces/global-auditor-api)
------------------------------------------------------------
Public:
  GET  /                    -> health + endpoint list
  GET  /health              -> {"status": "ok", ...}
  GET  /benchmarks          -> all niches
  GET  /benchmarks/{niche}  -> construction | mechanic | solar | medical | lease

Protected (x-api-key gateway + Postgres monthly quota, fastapi_gateway.py):
  POST /audit/construction  -> AuditRequest {text?, document_urls[], context_hint, country, currency, gemini_api_key?}
  POST /audit/mechanic      -> same schema
  POST /audit/solar         -> same schema
  POST /audit/medical       -> same schema
  POST /audit/lease         -> same schema

Webhooks (public):
  POST /webhook/site-live-audit         -> SiteLiveAuditRequest {text, audit_type, country, currency, site, email?, whatsapp?, context_hint?}
  POST /webhook/paystack-unlock-audit   -> PaystackUnlockRequest {reference, audit_id, access_token, email?}
  POST /webhook/save-lead               -> SaveLeadRequest {email?, whatsapp?, site, niche, country, currency, text?}
  POST /webhook/log-external-audit      -> external audit logging

Admin (protected, /admin/stats, /admin/leads/{id}, /dashboard)

Key constraint from deployed-service-maintenance skill: global-auditor-api is its own
repo (uvicorn app:app on Render free plan), NOT workspace-hub. Render env vars live in
the Render dashboard (sync: false): GEMINI_API_KEY set; DATABASE_URL + ADMIN_KEY required
per README. New secrets for this protocol (JWS_PRIVATE_KEY, CDP keys) must be added to
Render dashboard Environment, never to workspace-hub GitHub Secrets.

------------------------------------------------------------
3. RESEARCH FINDINGS
------------------------------------------------------------
3.1 MODEL CONTEXT PROTOCOL (MCP) — wrap FastAPI so machine clients auto-discover
--------------------------------------------------------------------
- Python SDK: `mcp` on PyPI (Model Context Protocol reference SDK).
  Core surface (from SDK; verify exact constructor names against the installed README):
    mcp.server.Server                  — low-level server, JSON-RPC 2.0 dispatch
    mcp.server.fastmcp.FastMCP         — decorator-style tool/resource/prompt registration (recommended)
    mcp.server.stdio.stdio_server      — stdio transport (local/dev)
    mcp.server.streamable_http         — Streamable HTTP transport (remote clients)
- JSON-RPC 2.0 methods to implement:
    initialize      -> capabilities {tools: {}, resources: {}, prompts: {}}
    tools/list      -> [{name, description, inputSchema: <JSON Schema draft-07>}]
    tools/call      -> {name, arguments} -> structured text/JSON result
    resources/list  -> optional benchmark docs
    resources/read  -> optional raw benchmark JSON
- Transport decision: run stdio for local machine-client dev; run Streamable HTTP
  (SSE-style) on a second port/path for remote clients. Same tool set on both.
- Mapping plan: one MCP tool per protected audit endpoint (+ benchmarks, save-lead).
  Each inputSchema mirrors the FastAPI pydantic model. Output = the audit JSON,
  JWS-signed (section 3.3) so clients can verify authenticity.
- Cost: $0. stdio/HTTP are free. No tokens, no paid MCP registry needed — clients
  point directly at our URL/stdio command.

3.2 COINBASE CDP (CONSUMER DEVELOPER PLATFORM) AGENTKIT SANDBOX — testnet USDC payments
--------------------------------------------------------------------------------------
- Packages: `cdp-sdk` + `coinbase-agentkit` (PyPI). Verify import paths (`cdp_agentkit_core`)
  against the package README after `pip install` — no network calls made yet to confirm.
- Wallet: `CdpWalletProvider` / `create_wallet` (or `create_smart_wallet`) generates a
  free EVM wallet. Testnet: Base Sepolia (recommended — USDC is bridged there, faucets
  exist) or Ethereum Sepolia.
- Funding: free testnet ETH from Base Sepolia faucet; free testnet USDC from Circle
  USDC faucet (faucet.circle.com) or Coinbase faucet. No real gas, no capital.
- CDP API keys: created free in Coinbase developer portal -> CDP_API_KEY_NAME +
  CDP_API_KEY_PRIVATE_KEY (ENV only, never committed). Not a paid tier.
- Gate logic: machine client deposits 0.1 testnet USDC to the API's wallet address,
  includes a payment reference (wallet address or transfer hash) in the request;
  middleware polls CDP for incoming USDC to our address matching the reference and
  amount >= 0.1; on match, releases the signed audit data.
- FLAG: Mainnet USDC requires real USDC + real gas (capital). PROHIBITED under $0 rule.
  Keep everything on Base Sepolia testnet with faucet funds. If a client wants mainnet,
  that is a separate paid product — out of scope here.
- Optional-not-required: AgentKit examples sometimes wire an LLM provider for
  autonomous spending. NOT required for our gate — we only verify incoming transfers.

3.3 JSON WEB SIGNATURES (JWS) — cryptographic proof of response authenticity
--------------------------------------------------------------------
- Python libs (all free PyPI, pick one): `python-jose` (`jose.jws.sign` / `jose.jws.verify`)
  or `PyJWT` (`jwt.encode` — JWT is JWS with claims; fine for pure JWS with no exp) or
  `cryptography` (raw JWS, more manual). Recommend `python-jose` for cleanest JWS API.
- Algorithm: ES256 (ECDSA P-256) — small signatures, strong. Private key = PEM-encoded
  EC private key read ONLY from `JWS_PRIVATE_KEY` env var at startup. Public key =
  matching PEM public key (can be derived from private key, or stored as
  `JWS_PUBLIC_KEY` env for verification services).
- Signing shape: JWS Compact Serialization -> base64url(header).base64url(payload).signature.
  Attach as response header `X-JWS-Signature` and/or body field `signature`.
  Header alg: ES256, typ: JWS. Payload = the exact JSON bytes the client receives
  (sign canonical serialization so verification is deterministic).
- Verification: client re-constructs payload bytes, verifies signature with our public
  key. Any tampering invalidates the signature.
- Cost: $0. Self-signed keys, free libraries. No certificate authority needed.

------------------------------------------------------------
4. TECHNICAL ARCHITECTURE DRAFTS
------------------------------------------------------------
4A. MCP SERVER WRAPPING global-auditor-api
------------------------------------------
New file (proposed): /workspaces/global-auditor-api/mcp_server.py
  - Imports the existing `app` or reuses endpoint logic by calling the same handler
    coroutines directly (avoid HTTP round-trip; same process, same DB pool).
  - FastMCP instance, name "global-auditor-api", instructions describing the 5 audit
    niches + benchmarks.
  - Tools (inputSchema mirrors pydantic models):
      audit_construction  -> POST /audit/construction
      audit_mechanic      -> POST /audit/mechanic
      audit_solar         -> POST /audit/solar
      audit_medical       -> POST /audit/medical
      audit_lease         -> POST /audit/lease
      benchmarks          -> GET /benchmarks[{/niche}]
      save_lead           -> POST /webhook/save-lead
      log_external_audit  -> POST /webhook/log-external-audit
  - Auth: the MCP tool forwards `x_gemini_api_key` (client-supplied optional) and
    requires the machine client's own `x-api-key` for /audit/* tools — gateway
    (fastapi_gateway.py) stays the enforcer. MCP layer does not store keys.
  - Every tool output is JWS-signed (section 4C) before returning.
  - Transports:
      stdio  -> `mcp_server.py` run locally by the machine client (stdio_server)
      streamable HTTP -> same module exposed on Render (or a sibling free web
                        service) at /mcp, so remote clients can POST JSON-RPC.
  - Layout: mcp_server.py imports from app.py (audit functions) + signer module.
    requirements.txt adds: mcp (and python-jose). No asyncpg change needed.

4B. COINBASE CDP SANDBOX MIDDLEWARE — 0.1 testnet USDC gate
----------------------------------------------------------
New file (proposed): /workspaces/global-auditor-api/cdp_gate.py
  - On startup: load CDP_API_KEY_NAME + CDP_API_KEY_PRIVATE_KEY from env; initialize
    CDP SDK; create/load testnet wallet (Base Sepolia) via CdpWalletProvider; log the
    wallet address (public) — never the private key.
  - State: pending payments mapping {payment_reference: {amount_usdc, audit_id, fulfilled: bool}}
    kept in memory for the prototype; Postgres table `agent_payments` for production
    durability (same DATABASE_URL, free tier).
  - Middleware flow (FastAPI middleware or dependency):
      1. Client request to /audit/* includes header `X-Payment-Reference` and
         `X-Payer-Wallet`.
      2. Middleware queries CDP for incoming USDC transfers to API wallet address
         matching reference + amount >= 0.1 testnet USDC (poll, e.g. every 15s for
         up to 5 min, or webhook if CDP supports it — verify).
      3. If confirmed: insert `agent_payments` row (paid = true), set X-Quota-Remaining
         bypass, let the audit run, return JWS-signed result.
      4. If not confirmed: return 402 Payment Required with API wallet address and
         instructions ("send 0.1 testnet USDC to 0x... with reference X").
  - Release condition: on-chain confirmation count met (e.g. 1–2 blocks on Base Sepolia).
  - Refunds: not implemented in v1 (testnet funds, no real value).
  - FLAG to verify: CDP SDK testnet network config constants and balance-query API
    names — confirm against cdp-sdk docs after install.

4C. DATA SIGNER — JWS signatures from .env key
----------------------------------------------
New file (proposed): /workspaces/global-auditor-api/jws_signer.py
  - At import: `JWS_PRIVATE_KEY_PEM = os.environ["JWS_PRIVATE_KEY"]`; raise clear
    startup error if missing (fail closed, no audit served unsigned).
    Load once; NEVER log, never return in responses, never write to disk.
  - `sign(payload: dict) -> str`: canonical JSON (sort_keys, separators), ES256 sign
    via python-jose `jws.sign`, return JWS Compact Serialization string.
  - `verify(jws_string: str, public_key_pem: str) -> dict`: `jws.verify`, return
    payload on success, raise on failure/tampering.
  - Integration: every /audit/* and /benchmarks response gets header
    `X-JWS-Signature: <compact JWS>` plus body field `signature`. Machine clients
    verify with the published public key (Render env `JWS_PUBLIC_KEY`, or derivable
    from private key at setup time).
  - Key storage: local `.env` (gitignored); Render: dashboard Environment variables
    (sync: false). Rotation: generate new EC key pair, update Render env, redeploy;
    old public key no longer verifies new signatures — version via `kid` header if
    needed later.

------------------------------------------------------------
5. $0 AUDIT — CAPITAL CHECK
------------------------------------------------------------
Item                              Cost?   Verdict / Free alternative
--------------------------------------------------------------------
MCP SDK + stdio/HTTP transport    $0      OK — `mcp` PyPI package, self-hosted
MCP public registry listing       $0      Not needed; clients connect to our URL
Coinbase CDP API keys             $0      OK — free in developer portal
Testnet wallet creation           $0      OK — Base Sepolia via AgentKit
Testnet ETH + USDC (faucets)      $0      OK — Base Sepolia faucets, Circle USDC faucet
Mainnet USDC / gas                $$$     FLAG — PROHIBITED. Stay on testnet only.
JWS libs + self-signed EC keys    $0      OK — python-jose / cryptography
Render free plan (existing)       $0      OK — already hosting global-auditor-api
Postgres on Render free tier      $0      OK — existing DATABASE_URL usage
Any LLM provider for autonomy     optional FLAG — not required for the gate; skip

Conclusion: No step requires upfront capital provided we remain on Base Sepolia
testnet with faucet funds and self-host MCP + JWS on the existing Render free web
service.

------------------------------------------------------------
6. SECURITY AUDIT — PRIVATE KEY HYGIENE
------------------------------------------------------------
1. `JWS_PRIVATE_KEY` is read exclusively from `os.environ` at module import in
   jws_signer.py. It never appears as a literal in any .py file.
2. Local `.env` is added to `.gitignore` (verify it is ignored; .env.example may list
   key NAMES only, never values).
3. Render dashboard Environment (sync: false) holds `JWS_PRIVATE_KEY` and, if used,
   `CDP_API_KEY_PRIVATE_KEY`. GitHub Secrets in workspace-hub do NOT reach Render — do
   not confuse the two vaults (per deployed-service-maintenance skill).
4. Private key is never logged, never included in HTTP responses, never in error
   bodies, never in the JWS itself (JWS carries signature only).
5. If a key is suspected compromised: generate new EC pair, update Render env,
   redeploy; publish new public key; clients re-verify against new key.

------------------------------------------------------------
7. NEXT STEPS (awaiting your go)
------------------------------------------------------------
1. `pip install mcp python-jose cdp-sdk coinbase-agentkit` in the global-auditor-api
   .venv and verify import paths (network permitting).
2. Write `jws_signer.py`, `mcp_server.py`, `cdp_gate.py` from the drafts above.
3. Add env vars to Render dashboard: JWS_PRIVATE_KEY, JWS_PUBLIC_KEY,
   CDP_API_KEY_NAME, CDP_API_KEY_PRIVATE_KEY (plus existing DATABASE_URL, ADMIN_KEY).
4. Test locally: run MCP stdio client against mcp_server.py; send 0.1 testnet USDC
   from Base Sepolia faucet to the API wallet; confirm gate releases a signed audit.
5. Deploy: commit global-auditor-api repo only; Render auto-deploys on main push.

Files touched in this session: none (plan doc only at
/workspaces/global-auditor-api/AGENTIC_API_PLAN.md). No production code written yet.