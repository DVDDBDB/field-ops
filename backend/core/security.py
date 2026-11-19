import os
import secrets
import string
import uuid
from datetime import datetime, timedelta

import bcrypt
import jwt

from core.models import utcnow

JWT_ALGORITHM = "HS256"
SESSION_DAYS = int(os.environ["SESSION_DAYS"])
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 8


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def new_temp_password() -> str:
    """Readable temp password, e.g. 'Fp-7KQM-4829' (no ambiguous chars)."""
    letters = "ABCDEFGHJKMNPQRSTUVWXYZ"
    part1 = "".join(secrets.choice(letters) for _ in range(4))
    part2 = "".join(secrets.choice(string.digits) for _ in range(4))
    return f"Fp-{part1}-{part2}"


def new_session_id() -> str:
    return uuid.uuid4().hex


def session_expiry() -> datetime:
    return utcnow() + timedelta(days=SESSION_DAYS)


def create_token(user_id: str, company_id: str, sid: str, expires_at: datetime) -> str:
    payload = {"sub": user_id, "cid": company_id, "sid": sid, "exp": expires_at, "type": "access"}
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, os.environ["JWT_SECRET"], algorithms=[JWT_ALGORITHM])
