from __future__ import annotations

from openai import AuthenticationError, OpenAI

from src.config import settings


def build_embedding_client(api_key: str | None = None) -> OpenAI:
    settings.validate_embedding()
    return OpenAI(
        api_key=api_key or settings.qwen_embedding_api_key,
        base_url=settings.qwen_embedding_base_url,
        timeout=settings.qwen_timeout_seconds,
    )


def embed_texts(texts: list[str], *, batch_size: int | None = None) -> list[list[float]]:
    if not texts:
        return []

    embedding_model = settings.qwen_embedding_model
    print(f"[EMBEDDING] model = {embedding_model}")

    embeddings: list[list[float]] = []
    effective_batch_size = min(batch_size or settings.embedding_batch_size, 10)
    candidate_keys = [settings.qwen_embedding_api_key]
    if settings.qwen_api_key and settings.qwen_api_key not in candidate_keys:
        candidate_keys.append(settings.qwen_api_key)

    last_error: Exception | None = None
    for api_key in candidate_keys:
        client = build_embedding_client(api_key=api_key)
        embeddings = []
        try:
            for start in range(0, len(texts), effective_batch_size):
                batch = texts[start : start + effective_batch_size]
                response = client.embeddings.create(
                    model=embedding_model,
                    input=batch,
                )
                ordered = sorted(response.data, key=lambda item: item.index)
                embeddings.extend([item.embedding for item in ordered])
            return embeddings
        except AuthenticationError as exc:
            last_error = exc
            continue

    if last_error is not None:
        raise last_error

    return embeddings


def embed_query(text: str) -> list[float]:
    vectors = embed_texts([text], batch_size=1)
    return vectors[0]
