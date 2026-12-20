"""
JSON Web Signature (JWS) signer for the Global Auditor API.

Signs outgoing JSON payloads with ES256 (ECDSA P-256) so AI agents can
cryptographically prove the data originated from this service and has not
been tampered with in transit.

SECURITY: The private key is read STRICTLY from the JWS_PRIVATE_KEY
environment variable at runtime. It is never hardcoded, never logged,
never returned in responses, and never written to disk. If the variable
is absent, signing is skipped gracefully (callers must configure the key
in production / Render Dashboard -> Environment).
"""
import json
import os
from typing import Any, Dict, Optional

from jose import jws, JWSError

_ALGORITHM = "ES256"


def _load_private_key() -> Optional[str]:
    """Read the ES256 private key (PEM) from the environment.

    Returns None when not configured so the service can still run
    locally without a key; production must set JWS_PRIVATE_KEY.
    """
    return os.environ.get("JWS_PRIVATE_KEY", "").strip() or None


def sign_payload(data: Dict[str, Any]) -> str:
    """Sign a JSON-serializable dict and return the JWS Compact Serialization.

    The payload is serialized deterministically (sorted keys, compact
    separators) so any client holding the public key can reproduce and
    verify the signature. Raises JWSError if the key is invalid or
    signing fails; raises RuntimeError if JWS_PRIVATE_KEY is unset.
    """
    private_key = _load_private_key()
    if not private_key:
        raise RuntimeError(
            "JWS_PRIVATE_KEY environment variable is required for JWS signing. "
            "Set it in Render Dashboard -> Environment (never commit it to Git)."
        )
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return jws.sign(payload, private_key, algorithm=_ALGORITHM)


def sign_payload_optional(data: Dict[str, Any]) -> Optional[str]:
    """Like sign_payload, but returns None (no signature) when the key is unset.

    Useful for graceful local development. Production should require the key
    via sign_payload().
    """
    private_key = _load_private_key()
    if not private_key:
        return None
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return jws.sign(payload, private_key, algorithm=_ALGORITHM)


def verify_signature(jws_string: str, public_key_pem: str) -> Dict[str, Any]:
    """Verify a JWS Compact Serialization and return the decoded payload dict.

    Raises jose.JWSError if the signature is invalid, the token is tampered,
    or the algorithm does not match.
    """
    payload = jws.verify(jws_string, public_key_pem, algorithms=[_ALGORITHM])
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    return json.loads(payload)
