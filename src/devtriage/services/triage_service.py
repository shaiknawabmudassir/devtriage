"""Business logic for reading-note triage, Ollama calls, and deterministic fallback."""

import time
from dataclasses import replace
from typing import Literal

import httpx

from devtriage.config import RetryPolicy, Settings
from devtriage.resiliance import RetryableHTTPError, call_with_retry
from devtriage.schema.triage_dto import TriageRequestDTO, TriageResponseDTO


class TriageService:
    """Encapsulates triage rules and resilient Ollama calls using a shared HTTP client."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._http_client = http_client

    @staticmethod
    def _fallback_triage(
        req: TriageRequestDTO,
    ) -> tuple[Literal["read_now", "reference", "skip"], list[str], str]:
        """Deterministic rule-based triage when Ollama is disabled or unavailable."""
        text = f"{req.title} {req.notes}".lower()

        tags: list[str] = [req.source_type]
        for kw in ("eval", "rag", "agent", "latency", "sql", "fastapi", "ollama"):
            if kw in text:
                tags.append(kw)

        if req.source_type == "paper" or "benchmark" in text or "eval" in text:
            bucket: Literal["read_now", "reference", "skip"] = "read_now"
        elif "release" in text or "changelog" in text or "docs" in text:
            bucket = "reference"
        else:
            bucket = "skip" if len(text.split()) < 8 else "reference"

        summary = f"{req.title.strip()}: {req.notes.strip()[:140]}"
        return bucket, tags[:5], summary

    async def _post_ollama_once(self, req: TriageRequestDTO) -> str | None:
        """Single HTTP POST attempt to Ollama."""
        prompt = (
            f"Summarize this {req.source_type} in one crisp sentence for a developer backlog.\n"
            f"Title: {req.title}\nNotes: {req.notes}"
        )
        payload = {
            "model": self._settings.ollama_model,
            "prompt": prompt,
            "stream": False,
        }
        resp = await self._http_client.post(self._settings.ollama_url, json=payload)
        if resp.status_code in {408, 429, 500, 502, 503, 504}:
            raise RetryableHTTPError(resp.status_code, f"Ollama returned {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        return (data.get("response") or "").strip() or None

    async def _call_ollama_summary(self, req: TriageRequestDTO) -> str | None:
        """Calls Ollama with retry policy; returns None on exhausted transient errors."""
        policy: RetryPolicy = self._settings.retry_policy
        if req.max_attempts is not None:
            policy = replace(policy, max_attempts=req.max_attempts)

        try:
            return await call_with_retry(lambda: self._post_ollama_once(req), policy)
        except Exception:  # noqa: BLE001 - graceful fallback to deterministic rules
            return None

    async def triage(self, req: TriageRequestDTO) -> TriageResponseDTO:
        """Compute baseline triage and optionally upgrade summary via Ollama."""
        start = time.perf_counter()

        bucket, tags, summary = self._fallback_triage(req)
        source: Literal["ollama", "fallback_rules"] = "fallback_rules"

        if req.use_ollama:
            llm_summary = await self._call_ollama_summary(req)
            if llm_summary:
                summary = llm_summary
                source = "ollama"

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return TriageResponseDTO(
            title=req.title.strip(),
            bucket=bucket,
            tags=tags,
            summary=summary,
            source=source,
            latency_ms=elapsed_ms,
        )