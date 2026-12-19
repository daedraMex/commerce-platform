"""Bearer authentication for the global print agent endpoints (ADR-0040)."""

from dataclasses import dataclass

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from apps.printing.domain.tokens import hash_agent_token
from config.dependencies import get_agent_token_repository


@dataclass(frozen=True, slots=True)
class AgentPrincipal:
    """The store and token a print agent request authenticated as."""

    store_id: int
    token_id: int


class AgentTokenAuthentication(BaseAuthentication):
    """Authenticate a print agent by the store token it sends as a bearer token."""

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header:
            raise AuthenticationFailed("Authentication credentials were not provided.")
        if len(header) != 2 or header[0].lower() != b"bearer":
            raise AuthenticationFailed("Use a bearer print agent token.")

        token = header[1].decode("utf-8", errors="ignore")
        record = get_agent_token_repository().active_by_hash(hash_agent_token(token))
        if record is None:
            raise AuthenticationFailed("The print agent token is not valid.")
        request.agent = AgentPrincipal(store_id=record.store_id, token_id=record.id)
        return (None, None)
