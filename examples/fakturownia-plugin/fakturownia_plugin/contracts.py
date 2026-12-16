"""Infrastructure ports. Production implementations must fail closed."""
from dataclasses import dataclass, field
from typing import Protocol


class PluginError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Session:
    # Issued by Authenticator after server-side CRM OAuth verification, not UI input.
    installation_id: str
    user_id: str
    grant_id: str
    access_token: str = field(repr=False)

    @property
    def owner(self):
        return (self.installation_id, self.user_id, self.grant_id)


@dataclass(frozen=True)
class Connection:
    account: str
    api_token: str = field(repr=False)
    revision: int = 1


class Authenticator(Protocol):
    def authenticate(self, request, *, mutation: bool) -> Session:
        """Validate plugin session; mutations additionally require CSRF validation."""
        ...

    def csrf_token(self, session: Session) -> str:
        """Return a nonce bound to this authenticated plugin session."""
        ...


class CrmAuthorization(Protocol):
    def check(self, session: Session, *, all_invoices: bool, client_id: int | None) -> dict | None:
        """Validate live grant/token and owner. Require the full-account permission
        for all_invoices. Otherwise return ONLY an accessible client's verified
        id/email/tax_no, or raise PluginError. Never trust browser-supplied identity.
        """
        ...


class CredentialStore(Protocol):
    def get(self, owner: tuple) -> Connection | None: ...
    def save(self, owner: tuple, connection: Connection, expected_revision: int) -> None:
        """Encrypt, increment revision and reject concurrent updates (409)."""
        ...
    def check_revision(self, owner: tuple, revision: int) -> None: ...


class Transport(Protocol):
    def get_json(self, url: str, *, params: dict) -> dict | list:
        """Pinned public HTTPS, no redirects, bounded IO, sanitized errors."""
        ...
