"""Same-origin test server for the production bundle and real FastAPI routes."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.staticfiles import StaticFiles

from app.audit.store import transaction
from app.core.config import settings
from app.core.identity import digest

from app.core.config import PROJECT_ROOT
from app.main import app

sandbox = TemporaryDirectory()
settings.HR_POLICY_FILE = settings.HR_POLICY_SHA256 = ""
settings.REVIEW_DB = Path(sandbox.name) / "browser.sqlite3"
with transaction(write=True) as db:
    for name in ("requester", "manager", "second"):
        role = "manager" if name == "second" else name
        db.execute("INSERT INTO identities VALUES (?, ?, ?)",
                   (name, role, digest(os.environ["E2E_" + name.upper()])))

app.mount("/", StaticFiles(directory=PROJECT_ROOT / "frontend/dist-e2e", html=True))
