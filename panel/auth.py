import os
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from fastapi import Header, HTTPException

from . import db

# Used only to sign session tokens (not the admin secret itself).
SESSION_SIGNING_KEY = os.environ.get("PANEL_SESSION_KEY", "change-me-session-key")
_serializer = URLSafeTimedSerializer(SESSION_SIGNING_KEY)

SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days


def check_admin_secret(candidate: str) -> bool:
    real_secret = db.get_or_create_admin_secret()
    return candidate == real_secret


def issue_token() -> str:
    return _serializer.dumps({"role": "admin"})


def verify_token(token: str) -> bool:
    try:
        _serializer.loads(token, max_age=SESSION_MAX_AGE)
        return True
    except (BadSignature, SignatureExpired):
        return False


async def require_auth(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.removeprefix("Bearer ").strip()
    if not verify_token(token):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return True
