import re
from sqlalchemy import case, select
from sqlalchemy.orm import contains_eager

from app.core.database import SessionLocal
from app.ingestion.service import PUBLIC_DOCUMENTS
from app.models import Document, DocumentChunk
from app.retrieval.embeddings import generate_embedding


def published_documents():
    return (
        Document.is_active, Document.published,
        Document.source_key.in_(PUBLIC_DOCUMENTS.values()),
    )


def search_chunks(db, query, top_k, semantic):
    statement = (select(DocumentChunk).join(DocumentChunk.document)
                 .options(contains_eager(DocumentChunk.document))
                 .where(*published_documents()))
    if semantic:
        vector = generate_embedding(query, task_type="RETRIEVAL_QUERY")
        distance = DocumentChunk.embedding.cosine_distance(vector).label("distance")
        statement = (statement.add_columns(distance)
                     .where(DocumentChunk.embedding.is_not(None))
                     .order_by(distance, DocumentChunk.id))
        return db.execute(statement.limit(top_k)).all()

    words = sorted(set(re.findall(r"[a-z0-9]+", query.lower())) - {
        "a", "an", "the", "of", "is", "what", "for", "do", "i", "on", "to", "in", "how",
    })[:24]
    if not words:
        return []
    score = sum(case((DocumentChunk.content.ilike(f"%{word}%"), 1), else_=0) for word in words)
    statement = statement.where(score > 0).order_by(
        score.desc(), Document.source_type, DocumentChunk.id
    ).limit(top_k)
    return [(chunk, None) for chunk in db.scalars(statement)]


def semantic_search(query: str, top_k: int = 5):
    with SessionLocal() as db:
        return search_chunks(db, query, top_k, semantic=True)


if __name__ == "__main__":

    query = (
        "What is the approval requirement "
        "for a 75000 INR refund?"
    )

    results = semantic_search(
        query,
        top_k=5,
    )

    print()
    print("=" * 70)
    print("COMPANY BRAIN SEMANTIC SEARCH")
    print("=" * 70)
    print()
    print("QUERY:")
    print(query)
    print()

    for rank, (chunk, distance) in enumerate(
        results,
        start=1
    ):

        print("-" * 70)
        print(f"RESULT {rank}")
        print(f"Chunk ID : {chunk.id}")
        print(f"Distance : {distance:.4f}")
        print()
        print(chunk.content[:1000])
        print()
