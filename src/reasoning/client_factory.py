"""Factory for creating VLM inference clients.

Auto-detection priority:
1. COSMOS_BACKEND=huggingface (explicit override)
2. COSMOS_BASE_URL set -> explicit HTTP endpoint
3. torch installed + GPU (CUDA/MPS) available -> HuggingFace local (real Cosmos)
4. Fallback -> Ollama local (qwen3-vl:8b)
"""

import logging
import os

from src.reasoning.cosmos_client import CosmosClient

logger = logging.getLogger(__name__)


def _has_gpu_backend() -> bool:
    """Check if torch is installed and a GPU (CUDA or MPS) is available."""
    try:
        import torch
    except ImportError:
        return False
    return torch.cuda.is_available() or torch.backends.mps.is_available()


def create_cosmos_client() -> CosmosClient:
    """Create VLM inference client with backend auto-detection.

    Priority:
    1. COSMOS_BACKEND=huggingface (explicit override)
    2. COSMOS_BASE_URL set -> explicit HTTP endpoint
    3. torch + GPU available -> HuggingFace local (real Cosmos Reason2)
    4. Fallback -> Ollama local (qwen3-vl:8b)

    Returns:
        A configured client ready for inference.
    """
    backend = os.environ.get("COSMOS_BACKEND", "").lower()

    # 1. Explicit HuggingFace override
    if backend == "huggingface":
        logger.info("COSMOS_BACKEND=huggingface — using HuggingFace local inference")
        return _create_local_client()

    # 2. Explicit custom URL -> use HTTP client
    if os.environ.get("COSMOS_BASE_URL"):
        return CosmosClient()

    # 3. Auto-detect: torch + GPU available -> HuggingFace (real Cosmos)
    if _has_gpu_backend():
        logger.info("GPU detected with torch — auto-selecting HuggingFace local inference")
        return _create_local_client()

    # 4. Fallback: Ollama local
    logger.info("No GPU/torch detected — falling back to Ollama local")
    return CosmosClient()


def _create_local_client() -> CosmosClient:
    """Create and load a LocalCosmosClient."""
    from src.reasoning.local_client import LocalCosmosClient

    client = LocalCosmosClient()
    client.load_model()
    return client  # type: ignore[return-value]
