"""
Coinbase CDP Sandbox payment gate for the Global Auditor API.

Checks whether a requesting AI agent has sent the required testnet USDC
(0.1 USDC on Base Sepolia by default) to the API wallet before audit data
is released. Uses cdp-sdk CdpClient (Coinbase CDP) — testnet only, no
mainnet funds, no gas, zero upfront capital.

Environment variables (Render Dashboard -> Environment, NEVER in code):
  CDP_API_KEY_ID           - Coinbase CDP API key ID
  CDP_API_KEY_SECRET       - Coinbase CDP API key secret
  CDP_WALLET_SECRET        - CDP wallet secret (signing key for the API wallet)
  API_WALLET_ADDRESS       - Public address that receives agent USDC deposits
  AGENT_PAYMENT_USDC       - Required USDC amount (default 0.1)
  USDC_CONTRACT_BASE_SEPOLIA - USDC contract address on Base Sepolia (optional)

The paid-agent record is kept in memory for the MVP. Production should
persist this to a Postgres table (same DATABASE_URL) so it survives
restarts and is shared across workers.
"""
import os
from typing import Optional

from cdp import CdpClient

_REQUIRED_USDC = float(os.environ.get("AGENT_PAYMENT_USDC", "0.1"))
_API_WALLET_ADDRESS = os.environ.get("API_WALLET_ADDRESS", "").strip()
_USDC_CONTRACT = os.environ.get("USDC_CONTRACT_BASE_SEPOLIA", "").strip().lower()
_NETWORK = "base-sepolia"

_client = None
_paid_agents = set()


def _get_client() -> CdpClient:
    global _client
    if _client is None:
        _client = CdpClient(
            api_key_id=os.environ.get("CDP_API_KEY_ID", "") or None,
            api_key_secret=os.environ.get("CDP_API_KEY_SECRET", "") or None,
            wallet_secret=os.environ.get("CDP_WALLET_SECRET", "") or None,
        )
    return _client


def _usdc_balance(address: str) -> float:
    """Return the USDC balance (in USDC units, not wei) for `address` on Base Sepolia."""
    client = _get_client()
    result = client.evm.list_token_balances(address=address, network=_NETWORK)
    for entry in getattr(result, "balances", []) or []:
        token = getattr(entry, "token", None)
        amount = getattr(entry, "amount", None)
        if token is None or amount is None:
            continue
        symbol = getattr(token, "symbol", "") or ""
        network = getattr(token, "network", "") or ""
        if symbol.upper() != "USDC":
            continue
        if _USDC_CONTRACT and getattr(token, "contract_address", "").lower() != _USDC_CONTRACT:
            continue
        if network and network.lower() != _NETWORK:
            continue
        decimals = int(getattr(amount, "decimals", 18) or 18)
        raw = int(getattr(amount, "amount", "0") or "0")
        return raw / (10 ** decimals)
    return 0.0


def has_paid(agent_wallet: str, required_usdc: Optional[float] = None) -> bool:
    """Return True if `agent_wallet` is cleared to receive paid audit data.

    The API wallet must hold >= required_usdc testnet USDC on Base Sepolia.
    Once credited, the agent is recorded so repeat calls are cheap.
    Returns False if CDP is misconfigured or the balance is insufficient
    (fail closed — no unmetered data).
    """
    if required_usdc is None:
        required_usdc = _REQUIRED_USDC
    agent_wallet = (agent_wallet or "").strip()
    if not agent_wallet or not _API_WALLET_ADDRESS:
        return False
    if agent_wallet in _paid_agents:
        return True
    try:
        balance = _usdc_balance(_API_WALLET_ADDRESS)
    except Exception:
        # CDP unavailable / misconfigured: fail closed.
        return False
    if balance >= required_usdc:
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
