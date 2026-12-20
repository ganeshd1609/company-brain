"""Provision synthetic pilot identities once. Never print keys to container logs."""

import json
import secrets
from pathlib import Path

from app.audit.store import transaction
from app.core.identity import digest

ACCOUNTS = {"operator": "manager", "reviewer-one": "manager", "reviewer-two": "manager",
            "requester-one": "requester", "requester-two": "requester"}


def provision(path: Path):
    keys = {name: secrets.token_urlsafe(32) for name in ACCOUNTS}
    with transaction(write=True) as db:
        if db.execute("SELECT 1 FROM identities LIMIT 1").fetchone():
            raise ValueError("Use a fresh pilot ledger. Existing identities were preserved.")
        db.executemany("INSERT INTO identities VALUES (?,?,?)",
                       [(name, role, digest(keys[name])) for name, role in ACCOUNTS.items()])
        with path.open("x", encoding="utf8") as output:
            path.chmod(0o600)
            json.dump(keys, output)


if __name__ == "__main__":
    provision(Path("/tmp/pilot-keys.json"))
