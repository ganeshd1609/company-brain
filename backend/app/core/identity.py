"""Issue or revoke a personal access key from the trusted local terminal."""

import argparse
import hashlib
import re
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.audit.store import transaction

ROLES = ("viewer", "requester", "manager", "agent")
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    name: str
    role: str


def digest(key: str):
    return hashlib.sha256(key.encode()).hexdigest()


def issue(name: str, role: str):
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{1,49}", name) or role not in ROLES or name == "system":
        raise ValueError("Use a lowercase account name and a supported role.")
    key = secrets.token_urlsafe(32)
    with transaction(write=True) as db:
        db.execute("""INSERT INTO identities VALUES (?, ?, ?)
                      ON CONFLICT(name) DO UPDATE SET role=excluded.role, digest=excluded.digest""",
                   (name, role, digest(key)))
    return key


def revoke(name: str):
    with transaction(write=True) as db:
        db.execute("UPDATE identities SET digest=NULL WHERE name=?", (name,))


def current_actor(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials:
        with transaction() as db:
            row = db.execute("SELECT name, role FROM identities WHERE digest=?",
                             (digest(credentials.credentials),)).fetchone()
        if row and row["role"] in ROLES:
            return Actor(**row)
    raise HTTPException(401, "A valid access key is required.", headers={"WWW-Authenticate": "Bearer"})


def planner(actor: Actor = Depends(current_actor)):
    if actor.role not in ("requester", "agent", "manager"):
        raise HTTPException(403, "Planning access required.")
    return actor


def manager(actor: Actor = Depends(current_actor)):
    if actor.role != "manager":
        raise HTTPException(403, "Customer Operations Manager access required.")
    return actor


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("issue", "revoke"))
    parser.add_argument("name")
    parser.add_argument("role", nargs="?", choices=ROLES)
    args = parser.parse_args()
    if args.action == "issue":
        if not args.role:
            parser.error("Specify a role to issue a key.")
        print(issue(args.name, args.role))
    else:
        revoke(args.name)
