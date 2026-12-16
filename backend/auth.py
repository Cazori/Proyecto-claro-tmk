import os
import secrets
from fastapi import Header, HTTPException


def _extract_admin_token(
    x_admin_token: str | None,
    authorization: str | None,
) -> str | None:
    """Extract admin token from X-Admin-Token or Authorization: Bearer <token>."""
    if x_admin_token and x_admin_token.strip():
        return x_admin_token.strip()
    if authorization:
        scheme, _, param = authorization.partition(" ")
        if scheme.lower() == "bearer" and param.strip():
            return param.strip()
    return None


DEFAULT_ADMIN_TOKEN = "TEC123"


async def require_admin(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """Validate admin token against CLEO_ADMIN_TOKEN (defaults to TEC123).

    Behavior:
    - If CLEO_ADMIN_TOKEN is unset/empty -> uses DEFAULT_ADMIN_TOKEN ("TEC123").
    - If neither X-Admin-Token nor Bearer token is supplied -> HTTP 401.
    - If supplied token does not match -> HTTP 403.
    """
    expected = os.getenv("CLEO_ADMIN_TOKEN", "").strip() or DEFAULT_ADMIN_TOKEN

    provided = _extract_admin_token(x_admin_token, authorization)
    if not provided:
        raise HTTPException(
            status_code=401,
            detail="Se requiere token de administrador (X-Admin-Token o Bearer).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=403,
            detail="Token de administrador inválido.",
        )

    return provided
