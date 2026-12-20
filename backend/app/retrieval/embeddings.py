from functools import lru_cache

from google import genai
from google.genai import types

from app.core.config import settings


MODEL_NAME = "gemini-embedding-001"
OUTPUT_DIMENSIONALITY = 1536


def get_client():
    if not settings.ALLOW_EXTERNAL_EMBEDDINGS:
        raise RuntimeError("External embeddings disabled")
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is required for semantic search")
    return _client(settings.GEMINI_API_KEY)


@lru_cache(maxsize=1)
def _client(key: str):
    return genai.Client(api_key=key)


def generate_embedding(
    text: str,
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[float]:

    response = get_client().models.embed_content(
        model=MODEL_NAME,
        contents=text,
        config=types.EmbedContentConfig(
            output_dimensionality=OUTPUT_DIMENSIONALITY,
            task_type=task_type,
        ),
    )

    return response.embeddings[0].values


def generate_embeddings(
    texts: list[str],
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[list[float]]:

    if not texts:
        return []

    response = get_client().models.embed_content(
        model=MODEL_NAME,
        contents=texts,
        config=types.EmbedContentConfig(
            output_dimensionality=OUTPUT_DIMENSIONALITY,
            task_type=task_type,
        ),
    )

    return [
        embedding.values
        for embedding in response.embeddings
    ]
