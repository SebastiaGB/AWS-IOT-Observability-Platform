"""Local development authentication and provider-independent authorization.

The mock bearer values below are deliberately public test fixtures. They are
accepted only when AUTH_MODE=mock and must never be treated as production
credentials. Cognito token validation is intentionally not implemented here.
"""

import os
from dataclasses import dataclass
from typing import Protocol

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


@dataclass(frozen=True)
class AuthenticatedUser:
    sub: str
    role: str


class IdentityProvider(Protocol):
    def authenticate(self, token: str | None) -> AuthenticatedUser:
        """Resolve a bearer token into an application identity."""


class LocalMockIdentityProvider:
    """Development-only token map, selected explicitly with AUTH_MODE=mock."""

    _identities = {
        "dev-admin-token": AuthenticatedUser(sub="local-admin", role="admin"),
        "dev-viewer-token": AuthenticatedUser(sub="local-viewer", role="viewer"),
    }

    def authenticate(self, token: str | None) -> AuthenticatedUser:
        if token is None:
            raise unauthorized()
        identity = self._identities.get(token)
        if identity is None:
            raise unauthorized()
        return identity


_bearer = HTTPBearer(auto_error=False)
_mock_provider: IdentityProvider = LocalMockIdentityProvider()
_allowed_roles = frozenset({"admin", "viewer"})


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthenticatedUser:
    configured_mode = os.getenv("AUTH_MODE")
    mode = configured_mode.strip().lower() if configured_mode is not None else "disabled"
    token = credentials.credentials if credentials is not None else None

    if mode == "mock":
        identity = _mock_provider.authenticate(token)
    elif mode == "disabled":
        raise unauthorized()
    elif mode == "cognito":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cognito authentication is not configured",
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication mode is not supported",
        )

    if not identity.sub.strip():
        raise unauthorized()
    if identity.role not in _allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role is not authorized",
        )
    return identity


def require_admin(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    return user
