"""python -m apps.api.cli create-user --email a@b.c --name 'A B' --company <id|synthetic> --role controller
Password is read from the CREATE_USER_PASSWORD env var (no default credentials exist anywhere)."""
import argparse
import os

from sqlalchemy import select

from apps.api.auth import ROLES, hash_password
from core.config import validate_or_exit
from core.db.models import Company, Membership, User
from core.db.session import session_scope

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["create-user"])
ap.add_argument("--email", required=True)
ap.add_argument("--name", required=True)
ap.add_argument("--company", default="synthetic")
ap.add_argument("--role", choices=ROLES, required=True)
a = ap.parse_args()
validate_or_exit(("core",))
pw = os.environ.get("CREATE_USER_PASSWORD", "")
if len(pw) < 10:
    raise SystemExit("Set CREATE_USER_PASSWORD (min 10 chars) in the environment; there are no default credentials.")
with session_scope() as s:
    co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first() if a.company == "synthetic" else s.get(Company, a.company)
    u = s.execute(select(User).where(User.email == a.email)).scalar_one_or_none() or User(email=a.email, name=a.name, password_hash=hash_password(pw))
    s.add(u)
    s.flush()
    s.add(Membership(user_id=u.id, company_id=co.id, role=a.role))
    print(f"created {a.email} as {a.role} in {co.name}")
