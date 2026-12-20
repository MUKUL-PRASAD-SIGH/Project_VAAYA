import hmac
import os

from fastapi import HTTPException


def require_distinct_operator(
    *,
    provided_token: str | None,
    token_env: str,
    identity_env: str | None,
    other_token_envs: tuple[str, ...] = (),
    other_identity_envs: tuple[str, ...] = (),
    role_label: str,
) -> str:
    """Validate an operator bearer header using constant-time comparison and role separation."""
    expected = os.getenv(token_env, "").strip()
    identity = os.getenv(identity_env, "").strip() if identity_env else role_label
    if not expected or not identity:
        raise HTTPException(status_code=503, detail=f"{role_label} access is not configured on this API.")

    for other_env in other_token_envs:
        other_token = os.getenv(other_env, "").strip()
        if other_token and hmac.compare_digest(expected, other_token):
            raise HTTPException(status_code=503, detail=f"{role_label} must use a unique operator token.")

    for other_id_env in other_identity_envs:
        other_id = os.getenv(other_id_env, "").strip()
        if other_id and other_id == identity:
            raise HTTPException(status_code=503, detail=f"{role_label} must use a distinct operator identity.")

    if not provided_token or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail=f"{role_label} access was not accepted.")
    return identity
