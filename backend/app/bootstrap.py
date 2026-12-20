"""Initialize the single-host sample stack before accepting traffic."""

import os
import subprocess
import sys

from app.core.config import PROJECT_ROOT
from app.core.database import SessionLocal
from app.graph.load_techmart_graph import load_graph
from app.graph.neo4j_schema import initialize_graph
from app.ingestion.service import ingest_directory


def main():
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    with SessionLocal() as db:
        ingest_directory(db, PROJECT_ROOT / "data/documents")
    initialize_graph()
    load_graph()
    os.execl(sys.executable, sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "0.0.0.0", "--no-access-log")


if __name__ == "__main__":
    main()
