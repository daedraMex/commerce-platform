"""Agent token generation and hashing; only the hash is stored (ADR-0040)."""

import hashlib
import secrets

AGENT_TOKEN_BYTES = 32


def generate_agent_token() -> str:
    """Return a fresh opaque bearer token, shown once when it is created."""
    return secrets.token_urlsafe(AGENT_TOKEN_BYTES)


def hash_agent_token(token: str) -> str:
    """Return the SHA-256 hex digest the backend stores for a token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
