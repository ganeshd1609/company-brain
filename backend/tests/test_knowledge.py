import os
import shutil
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.api import knowledge
from app.core.config import settings
from app.core.database import Base, get_db
from app.ingestion import service
from app.main import app
from app.models.database_models import Document, IngestionRun
from app.retrieval import index_embeddings, semantic_search

pytestmark = pytest.mark.usefixtures("signed_in")
client = TestClient(app)
base = "/api/knowledge"
question = "Who approves an INR 75,000 refund?"


@pytest.fixture
def store():
    if os.getenv("RUN_DB_TESTS") != "1":
        pytest.skip("requires disposable PostgreSQL")
    schema = "kb_" + uuid4().hex
    engine = create_engine(settings.DATABASE_URL, connect_args={"prepare_threshold": None})
    try:
        with engine.connect() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
            conn.execute(text(f"SET LOCAL search_path TO {schema}, public"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execution_options(schema_translate_map={None: schema})
            Base.metadata.create_all(conn)
            factory = sessionmaker(bind=conn, join_transaction_mode="create_savepoint")

            def test_session():
                with factory() as db:
                    yield db

            app.dependency_overrides[get_db] = test_session
            yield factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_lifecycle_and_citations(store, tmp_path, monkeypatch):
    docs = tmp_path / "documents"
    shutil.copytree(service.DOCUMENTS, docs)
    monkeypatch.setattr(service, "DOCUMENTS", docs)
    (tmp_path / "email.txt").write_text("private refund details")
    (tmp_path / "broken.json").write_text("{")
    with store() as db:
        service.ingest_directory(db, tmp_path)
        run = db.scalar(select(IngestionRun))
        assert run.finished_at and run.processed == 5
        assert run.failures == [{"file": "broken.json", "error": "JSONDecodeError"}]
        private = db.scalar(select(Document.id).where(Document.published.is_(False)))
    listed = client.get(base + "/documents").json()["documents"]
    assert len(listed) == 4
    assert client.get(f"{base}/documents/{private}").status_code == 404
    assert not client.post(base + "/search", json={"query": "private"}).json()["results"]

    batches = []
    refund_vector = [1.0] + [0.0] * 1535

    def embed(texts, task_type):
        batches.append(texts)
        return [refund_vector if "TM-REFUND-001" in t else [0.0, 1.0] + [0.0] * 1534 for t in texts]

    monkeypatch.setattr(index_embeddings, "generate_embeddings", embed)
    monkeypatch.setattr(semantic_search, "generate_embedding", lambda *a, **kw: refund_vector)
    index_embeddings.index_embeddings(store)
    index_embeddings.index_embeddings(store)
    assert len(batches) == 1 and not any("private" in t for t in batches[0])
    for mode in ("keyword", "semantic"):
        hit = client.post(base + "/search", json={"query": question, "mode": mode}).json()["results"][0]
        assert hit["source_id"] == "TM-REFUND-001" and hit["version"] == "2.1"
        assert hit["distance"] == (0 if mode == "semantic" else None)
        assert hit["chunk_id"] and "greater than INR 50,000" in hit["content"]
        assert "Customer Operations Manager" in " ".join(hit["content"].split())
        assert hit["source"] == "refund_policy_v2.1.md"

    old = docs / hit["source"]
    new = docs / "refund_policy_v2.2.md"
    new.write_text(old.read_text(encoding="utf8").replace("Version: 2.1", "Version: 2.2"), encoding="utf8")
    with store() as db:
        updated = service.ingest_file(db, new)
        assert updated.revision == 2
        assert service.ingest_file(db, old).id == updated.id
    index_embeddings.index_embeddings(store)
    assert len(batches) == 2 and len(batches[-1]) == 1
    assert client.get(f"{base}/documents/{hit['id']}").status_code == 404
    matches = client.post(base + "/search", json={"query": question, "mode": "semantic"}).json()["results"]
    assert matches[0]["version"] == "2.2" and all(row["id"] != hit["id"] for row in matches)


def test_bounds_and_order(monkeypatch):
    assert client.post(base + "/search", json={"query": "  "}).status_code == 422
    assert client.post(base + "/search", json={"query": question, "limit": 21}).status_code == 422
    assert client.get(base + "/orders/INVALID").status_code == 422
    driver = MagicMock()
    monkeypatch.setattr(knowledge, "get_driver", lambda: driver)
    session = driver.__enter__.return_value.session.return_value.__enter__.return_value
    session.run.return_value.single.return_value = None
    assert client.get(base + "/orders/ORD-123").status_code == 404
    assert session.run.call_args.kwargs == {"order_id": "ORD-123"}
    assert "LIMIT 1" in session.run.call_args.args[0]


@pytest.mark.skipif(os.getenv("RUN_GRAPH_TESTS") != "1", reason="requires disposable Neo4j")
def test_live_graph():
    from app.graph.load_techmart_graph import load_graph
    from app.graph.neo4j_schema import initialize_graph

    initialize_graph()
    load_graph()
    load_graph()
    assert client.get(base + "/orders/ORD-18291").json() == {
        "order_id": "ORD-18291", "customer_id": "CUST-1001",
        "policy_id": "TM-REFUND-001", "policy_version": "2.1",
        "procedure_id": "TM-SOP-REFUND-001",
    }
