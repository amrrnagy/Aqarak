"""Multilingual sentence-transformer embedding function for semantic retrieval."""

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)
DEFAULT_MULTILINGUAL_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


def default_embedding_function() -> Any:
    """Return a multilingual embedding function with fallback to Chroma's default."""
    model_name = os.getenv("EMBEDDING_MODEL", "").strip() or DEFAULT_MULTILINGUAL_MODEL
    try:
        from chromadb.utils.embedding_functions import (
            SentenceTransformerEmbeddingFunction,
        )

        logger.info("Using multilingual embedding model: %s", model_name)
        return SentenceTransformerEmbeddingFunction(model_name=model_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Multilingual embedding model unavailable (%s); falling back to Chroma default",
            exc,
        )
        try:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        except ImportError as import_exc:
            raise RuntimeError(
                "ChromaDB is required for vector embedding; install requirements.txt"
            ) from import_exc
        return DefaultEmbeddingFunction()