"""Pydantic v2 DTOs for request/response validation."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponseDTO(BaseModel):
    """Response payload for liveness/health checks."""

    status: Literal["ok"]
    service: str
    ollama_model: str


class TriageRequestDTO(BaseModel):
    """Incoming payload representing a saved article, paper, repo, or video note."""

    title: str = Field(..., min_length=1, max_length=200)
    notes: str = Field(..., min_length=1, max_length=4000)
    source_type: Literal["article", "paper", "repo", "video"] = "article"
    use_ollama: bool = True
    max_attempts: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Optional per-request retry override.",
    )


class TriageResponseDTO(BaseModel):
    """Structured triage result returned to callers."""

    title: str
    bucket: Literal["read_now", "reference", "skip"]
    tags: list[str]
    summary: str
    source: Literal["ollama", "fallback_rules"]
    latency_ms: float