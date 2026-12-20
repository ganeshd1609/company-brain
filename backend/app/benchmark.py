"""Offline ASGI benchmark with disposable credentials and real keyword queries."""

import json
import math
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.identity import issue
from app.main import app

QUESTIONS = {
    "TM-REFUND-001": [
        "How long is the refund window?", "Can I return a non-refundable product?",
        "Is a completed refund eligible again?", "When is automatic refund approval allowed?",
        "What is the limit in INR for automatic refunds?", "Who approves a large refund?",
        "What if the customer cannot be verified?", "What refund details must the audit record include?",
        "Can I refund a missing order?", "Is return eligibility based on calendar days?",
    ],
    "TM-SOP-REFUND-001": [
        "How do I verify customer identity?", "Which step retrieves the order?",
        "When do I retrieve the current refund policy?", "How do I determine the refund amount?",
        "When should I request manager approval?", "Which step executes the refund?",
        "Should I update the support ticket?", "When do I send refund confirmation?",
        "How do I create an audit record?", "What validation must precede execution?",
    ],
    "TM-COMP-002": [
        "Where do I escalate a repeated complaint?", "Which tier handles normal complaints?",
        "How do we classify severity?", "Is a fraud allegation high severity?",
        "Who handles a safety concern?", "Is an unresolved issue medium severity?",
        "Where do escalation decisions get recorded?", "Who handles a potential legal issue?",
        "What tier handles dissatisfaction?", "Who handles an executive escalation?",
    ],
    "TM-DISCOUNT-003": [
        "Who approves a 10% discount?", "Which discounts require a Sales Manager?",
        "Can sales representatives approve discounts?", "Who approves above 20 percent?",
        "When is Regional Sales Director approval needed?", "Can discounts be applied without recording a role?",
        "What is the discount approval policy?", "What about discounts greater than 10%?",
        "Who approves a 15% discount?", "What is the discount policy version?",
    ],
}


def measure(client, rate):
    times, reads = [], []
    hits = chars = 0
    docs = client.get("/api/knowledge/documents").raise_for_status().json()["documents"]
    for doc in docs:
        chunks = client.get(f"/api/knowledge/documents/{doc['id']}").raise_for_status().json()["chunks"]
        chars += sum(len(c["content"]) for c in chunks)
    for family, questions in QUESTIONS.items():
        for query in questions:
            chars += len(query)
            start = time.perf_counter()
            rows = client.post("/api/knowledge/search", json={"query": query, "limit": 3})
            times.append(time.perf_counter() - start)
            hits += any(r["source_id"] == family for r in rows.raise_for_status().json()["results"])
            start = time.perf_counter()
            client.get("/api/skills").raise_for_status()
            reads.append(time.perf_counter() - start)
    tokens = math.ceil(chars / 4)
    p95 = lambda values: round(sorted(values)[math.ceil(len(values) * .95) - 1] * 1000, 2)
    return {"questions": len(times), "hits": hits, "search_p95_ms": p95(times),
            "skills_p95_ms": p95(reads), "estimated_tokens": tokens,
            "assumed_usd_per_million": rate, "estimated_usd": round(tokens * rate / 1e6, 6)}


def main():
    with TemporaryDirectory() as tmp:
        settings.REVIEW_DB = Path(tmp) / "benchmark.sqlite3"
        key = issue("benchmark", "viewer")
        with TestClient(app, headers={"Authorization": "Bearer " + key}) as client:
            result = measure(client, float(os.getenv("USD_PER_MILLION", "1")))
        print(json.dumps(result))
        if result["hits"] < 36 or result["search_p95_ms"] >= 2000 or result["skills_p95_ms"] >= 1000:
            raise SystemExit("Staging performance target missed")


if __name__ == "__main__":
    main()
