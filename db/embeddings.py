from openai import OpenAI
from db.config import OPENAI_API_KEY, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


def embed_task(task: str) -> list[float]:
    """Convert a task description to a 1536-dimensional embedding vector."""
    client = _get_client()
    response = client.embeddings.create(
        input=task,
        model=EMBEDDING_MODEL,
        dimensions=EMBEDDING_DIMENSIONS,
    )
    return response.data[0].embedding
