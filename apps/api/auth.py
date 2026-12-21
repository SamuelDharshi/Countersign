from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import require
from core.db.models import Membership, User
from core.db.session import get_engine

ROLES = ("controller", "clerk", "auditor", "viewer")
TOKEN_TTL = 8 * 3600


def hash_password(pw: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    _, salt, h = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), h)


def make_token(user_id: str) -> str:
    return jwt.encode({"sub": user_id, "exp": int(time.time()) + TOKEN_TTL}, require("JWT_SECRET"), algorithm="HS256")


def db():
    with Session(get_engine()) as s:
        yield s
        s.commit()


@dataclass
class Principal:
    user: User
    session: Session

    def role_in(self, company_id: str) -> str:
        m = self.session.execute(select(Membership).where(Membership.user_id == self.user.id, Membership.company_id == company_id)).scalar_one_or_none()
        if m is None:
            raise HTTPException(403, "not a member of this company")
        return m.role


def principal(authorization: str = Header(default=""), s: Session = Depends(db)) -> Principal:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    try:
        sub = jwt.decode(authorization[7:], require("JWT_SECRET"), algorithms=["HS256"])["sub"]
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"invalid token: {e}") from e
    u = s.get(User, sub)
    if u is None:
        raise HTTPException(401, "unknown user")
    return Principal(u, s)


def need(p: Principal, company_id: str, *roles: str) -> str:
    role = p.role_in(company_id)
    if roles and role not in roles:
        raise HTTPException(403, f"role '{role}' may not do this; needs one of {list(roles)}")
    return role
