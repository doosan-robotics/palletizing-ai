"""Common pipeline models."""

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PipelineStageResult(BaseModel, Generic[T]):
    """Result wrapper for pipeline stages with partial failure support."""

    success: bool
    data: T | None = None
    error: str | None = None
    stage: str
    duration_ms: float
