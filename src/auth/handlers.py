"""
Authentication dependency factories for FastAPI.

Supports two modes configured via the YAML ``auth`` section:

* **http_bearer** — validates an ``Authorization: Bearer <token>`` header.
* **http_basic** — validates ``Authorization: Basic <base64>`` credentials.

If no ``auth`` block is present in the configuration the returned dependency
is a no-op that always succeeds.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPBearer,
)

from src.config.loader import AuthConfig


def build_auth_dependency(auth_config: AuthConfig):
    """Return a FastAPI dependency that enforces the configured auth scheme.

    Args:
        auth_config: The parsed ``AuthConfig`` from the YAML file, or
            ``None`` if authentication is disabled.

    Returns:
        An async callable suitable for use with ``Depends()``.
    """

    async def check_auth_noop() -> bool:
        return True

    if not auth_config:
        return check_auth_noop

    if auth_config.type == "http_bearer":
        credentials_type = Annotated[
            HTTPAuthorizationCredentials, Depends(HTTPBearer())
        ]
    elif auth_config.type == "http_basic":
        credentials_type = Annotated[
            HTTPBasicCredentials, Depends(HTTPBasic())
        ]
    else:
        raise ValueError(f"Invalid auth type: {auth_config.type}")

    async def check_auth(credentials: credentials_type) -> bool:
        if auth_config.type == "http_bearer":
            if credentials.credentials != auth_config.token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid API key",
                )
        elif auth_config.type == "http_basic":
            if (
                credentials.username != auth_config.username
                or credentials.password != auth_config.password
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid Username or Password",
                )
        return True

    return check_auth
