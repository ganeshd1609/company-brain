import json
import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.database_models import IngestionRun
from app.ingestion.parsers import parse_file
from app.ingestion.chunker import chunk_text
from app.ingestion.metadata import (
    calculate_file_hash,
    build_metadata,
)

from app.models import Document, DocumentChunk


SUPPORTED_EXTENSIONS = {
    ".txt",
    ".md",
    ".json",
    ".csv",
}


def detect_source_type(path: Path) -> str:

    name = path.name.lower()

    if "policy" in name:
        return "policy"

    if "sop" in name:
        return "sop"

    if path.suffix.lower() == ".csv":
        return "process_event_log"

    if "ticket" in name:
        return "support_ticket"

    if "email" in name:
        return "email"

    if "slack" in name:
        return "slack"

    if path.parent.name == "company":
        return "structured_company_data"

    return "unknown"


# Only these reviewed document families can be shown by the anonymous demo.
PUBLIC_DOCUMENTS = {
    "refund_policy": "TM-REFUND-001",
    "refund_processing_sop": "TM-SOP-REFUND-001",
    "complaint_escalation_policy": "TM-COMP-002",
    "discount_approval_policy": "TM-DISCOUNT-003",
}
DOCUMENTS = Path(__file__).resolve().parents[3] / "data" / "documents"


def ingest_file(db: Session, path: Path) -> Document:
    path = path.resolve()
    content = parse_file(path)
    digest = calculate_file_hash(path)
    family = re.sub(r"_v\d+(?:\.\d+)*$", "", path.stem)
    public_id = PUBLIC_DOCUMENTS.get(family) if path.parent == DOCUMENTS and path.suffix == ".md" else None
    key = public_id or str(path)
    version = None
    if public_id:
        match = re.search(r"^Version: (\d+(?:\.\d+)*)\s*$", content, re.M)
        if not match or not re.search(rf"^(Policy|SOP) ID: {public_id}\s*$", content, re.M):
            raise ValueError("Invalid published document identity or version")
        version = match[1]

    # Serialize competing imports of the same logical document.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})
    current = db.scalar(select(Document).where(
        Document.source_key == key, Document.is_active
    ).order_by(Document.revision.desc()).limit(1))
    if current:
        if current.content_hash == digest or (
            version and tuple(map(int, version.split("."))) < tuple(map(int, current.version.split(".")))
        ):
            db.commit()
            return current
        current.is_active = False

    # Re-ingest legacy records with an explicit visibility decision.
    for old in db.scalars(select(Document).where(
        Document.source_key.is_(None), Document.source_uri == str(path), Document.is_active
    )):
        old.is_active = False
    revision = current.revision + 1 if current else 1
    document = Document(
        title=content.splitlines()[0].removeprefix("# ") if public_id else path.stem,
        source_type=detect_source_type(path), source_uri=str(path),
        source_key=key, content_hash=digest, published=bool(public_id),
        version=version or str(revision), revision=revision, is_active=True,
    )
    metadata = build_metadata(path, digest)
    document.chunks = [
        DocumentChunk(chunk_index=i, content=chunk, metadata_json={**metadata, "chunk_index": i})
        for i, chunk in enumerate(chunk_text(content))
    ]
    db.add(document)
    db.commit()
    return document


def ingest_directory(db: Session, directory: Path):
    run = IngestionRun()
    db.add(run)
    db.commit()
    results = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            results.append(ingest_file(db, path))
            run.processed += 1
        except Exception as exc:
            db.rollback()
            run.failures = [*run.failures, {"file": path.name, "error": type(exc).__name__}]
            print('{"event":"ingestion_failed"}')
        db.commit()
    run.finished_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    print(json.dumps({"event": "ingestion_finished", "processed": run.processed, "failed": len(run.failures)}))
    return results
