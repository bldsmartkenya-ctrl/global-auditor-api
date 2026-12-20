"""
Read-only USDC payment gate for the Global Auditor API.

Checks whether a requesting AI agent holds the required testnet USDC
(0.1 USDC on Base Sepolia by default) via a public eth_call to the
USDC contract's balanceOf function.

No CDP client, no private keys, no wallet creation — read-only public RPC
only. Fail closed on any RPC error/timeout.
"""
import json
import os
import urllib.request
from typing import Optional

_BALANCE_OF_SELECTOR = "0x70a08231"
_REQUIRED_USDC = float(os.environ.get("AGENT_PAYMENT_USDC", "0.1"))
_USDC_CONTRACT = os.environ.get(
    "USDC_CONTRACT_BASE_SEPOLIA",
    "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
).strip().lower()
_RPC_URL = os.environ.get(
    "BASE_SEPOLIA_RPC_URL",
    "https://base-sepolia-rpc.publicnode.com",
).strip()
_USDC_DECIMALS = 6

_paid_agents = set()


def _pad_address(address: str) -> str:
    """Left-pad a hex address to 32 bytes (64 hex chars) for ABI encoding."""
    addr = address.lower()
    if addr.startswith("0x"):
        addr = addr[2:]
    return "0x" + addr.zfill(64)


def _usdc_balance_raw(agent_wallet: str) -> int:
    """Return the raw uint256 USDC balance (smallest units) for agent_wallet."""
    data = _BALANCE_OF_SELECTOR + _pad_address(agent_wallet)[2:]
    payload = json.dumps({
        "jsonrpc": "2.0",
        "method": "eth_call",
        "params": [{
            "to": _USDC_CONTRACT,
            "data": data,
        }, "latest"],
        "id": 1,
    }).encode("utf-8")
    req = urllib.request.Request(
        _RPC_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if "error" in result:
        raise RuntimeError(f"RPC error: {result['error']}")
    return int(result["result"], 16)


def has_paid(agent_wallet: str, required_usdc: Optional[float] = None) -> bool:
    """Return True if agent_wallet holds >= required_usdc testnet USDC on Base Sepolia.

    Read-only public RPC call. No CDP client, no private keys, no wallet creation.
    Fail closed on any RPC error/timeout.
    """
    if required_usdc is None:
        required_usdc = _REQUIRED_USDC
    agent_wallet = (agent_wallet or "").strip()
    if not agent_wallet:
        return False
    if agent_wallet in _paid_agents:
        return True
    try:
        raw_balance = _usdc_balance_raw(agent_wallet)
    except Exception:
        # RPC unavailable / misconfigured: fail closed.
        return False
    required_raw = int(required_usdc * 10 ** _USDC_DECIMALS)
    if raw_balance >= required_raw:
        _paid_agents.add(agent_wallet)
        return True
    return False


def reset_paid_agents():
    """Testing helper: clear the in-memory paid-agent record."""
    _paid_agents.clear()


def requires(amount_usdc: float):
    """Decorator-friendly factory: set the required USDC amount for a call."""
    def wrapper(func):
        def _wrapped(agent_wallet, *a, **k):
            return has_paid(agent_wallet, required_usdc=amount_usdc)
        return _wrapped
    return wrapper
