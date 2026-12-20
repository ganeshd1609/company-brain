from neo4j import GraphDatabase

from app.core.config import settings


def get_driver():
    return GraphDatabase.driver(
        settings.NEO4J_URI,
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        connection_timeout=3, max_transaction_retry_time=3,
    )
