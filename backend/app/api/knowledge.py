from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.graph.connection import get_driver
from app.models import Document, DocumentChunk
from app.retrieval.semantic_search import published_documents, search_chunks

router = APIRouter(prefix="/api/knowledge", tags=["Knowledge"])


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=500, pattern=r"\S")
    mode: Literal["keyword", "semantic"] = "keyword"
    limit: int = Field(default=8, ge=1, le=20)


def citation(doc):
    return {
        "id": doc.id, "source": Path(doc.source_uri).name, "source_id": doc.source_key,
        "title": doc.title, "version": doc.version, "revision": doc.revision,
        "type": doc.source_type,
    }


@router.get("/documents")
def documents(db: Session = Depends(get_db)):
    try:
        docs = db.scalars(select(Document).where(*published_documents()).order_by(Document.title))
        return {"documents": [citation(doc) for doc in docs]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Document store unavailable. Check PostgreSQL and migrations.") from exc


@router.get("/documents/{document_id}")
def preview(document_id: int, db: Session = Depends(get_db)):
    try:
        doc = db.scalar(select(Document).where(Document.id == document_id, *published_documents()))
        if not doc:
            raise HTTPException(404, "Source unavailable.")
        chunks = db.scalars(select(DocumentChunk).where(
            DocumentChunk.document_id == doc.id
        ).order_by(DocumentChunk.chunk_index).limit(50))
        return {**citation(doc), "chunks": [{"id": c.id, "content": c.content} for c in chunks]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Document store unavailable.") from exc


@router.post("/search")
def search(body: Search, db: Session = Depends(get_db)):
    try:
        rows = search_chunks(db, body.query, body.limit, body.mode == "semantic")
        return {"mode": body.mode, "results": [
            {**citation(chunk.document), "chunk_id": chunk.id, "content": chunk.content,
             "distance": distance} for chunk, distance in rows
        ]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Document store unavailable.") from exc
    except Exception as exc:
        if body.mode != "semantic":
            raise
        raise HTTPException(503, "Semantic search unavailable. Check Gemini settings or use keyword search.") from exc


@router.get("/orders/{order_id}")
def relationships(order_id: str = PathParam(pattern=r"^ORD-[0-9]{1,12}$")):
    try:
        with get_driver() as driver, driver.session() as session:
            result = session.run("""
                MATCH (c:Customer)-[:PLACED]->(o:Order {id: $order_id})
                      -[:SUBJECT_TO]->(p:Policy {id: 'TM-REFUND-001'})
                      -[:GUIDES]->(proc:Process {id: 'PROCESS-REFUND'})
                WHERE o.techmart_sample = true AND c.id = o.customer_id
                RETURN o.id AS order_id, c.id AS customer_id, p.id AS policy_id,
                       p.version AS policy_version, proc.source_id AS procedure_id
                LIMIT 1
            """, order_id=order_id).single()
            if not result:
                raise HTTPException(404, "No linked order found. Check the ID or reload the graph.")
            return result.data()
    except (DriverError, Neo4jError, OSError) as exc:
        raise HTTPException(503, "Order relationships unavailable. Check Neo4j and the graph loader.") from exc
