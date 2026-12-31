"""Contract and resilience tests for the devtriage HTTP API."""

import json

import httpx
import pytest


def _predict_with_retry_and_fallback(
    client: httpx.Client,
    payload: dict,
    *,
    max_retries: int = 3,
) -> dict:
    """Caller-side resilience wrapper: no retry on 4xx, bounded retries on 5xx/network."""
    last_exc: Exception | None = None

    for _attempt in range(1, max_retries + 1):
        try:
            resp = client.post("/predict", json=payload)
            if 400 <= resp.status_code < 500:
                resp.raise_for_status()
            if resp.status_code >= 500:
                raise httpx.HTTPStatusError(
                    f"Transient server error: {resp.status_code}",
                    request=resp.request,
                    response=resp,
                )
            return resp.json()
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500:
                raise
            last_exc = exc
        except httpx.RequestError as exc:
            last_exc = exc

    assert last_exc is not None
    return {
        "title": payload["title"],
        "bucket": "reference",
        "tags": ["fallback", "degraded-mode"],
        "summary": f"Fallback after {max_retries} failed attempts: {last_exc}",
        "source": "fallback_rules",
        "latency_ms": 0.0,
    }


def test_health_and_predict_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={"status": "ok", "service": "devtriage-api", "ollama_model": "qwen3:8"},
            )
        if request.url.path == "/predict":
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "title": body["title"],
                    "bucket": "read_now",
                    "tags": ["paper", "latency"],
                    "summary": "Measured recall@10 and p95 latency.",
                    "source": "fallback_rules",
                    "latency_ms": 1.2,
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    timeout = httpx.Timeout(connect=2.0, read=10.0, write=5.0, pool=2.0)

    with httpx.Client(base_url="http://127.0.0.1:8000", transport=transport, timeout=timeout) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        payload = {
            "title": "Hybrid BM25 + Rerank Notes",
            "notes": "Measured recall@10 and p95 latency on local docs",
            "source_type": "paper",
            "use_ollama": False,
        }
        result = _predict_with_retry_and_fallback(client, payload)
        assert result["bucket"] in {"read_now", "reference", "skip"}
        assert result["source"] in {"ollama", "fallback_rules"}


def test_no_retry_on_422_validation_error() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(422, json={"detail": [{"msg": "Field required"}]})

    transport = httpx.MockTransport(handler)
    with httpx.Client(base_url="http://127.0.0.1:8000", transport=transport) as client:
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            _predict_with_retry_and_fallback(client, {"title": "", "notes": ""})
        assert exc_info.value.response.status_code == 422
        assert calls == 1


def test_retries_5xx_then_falls_back() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"detail": "Service Unavailable"})

    transport = httpx.MockTransport(handler)
    with httpx.Client(base_url="http://127.0.0.1:8000", transport=transport) as client:
        payload = {
            "title": "Outage Check",
            "notes": "Simulating upstream 503s",
            "source_type": "article",
            "use_ollama": True,
            "max_attempts": 3,
        }
        result = _predict_with_retry_and_fallback(client, payload, max_retries=3)
        assert calls == 3
        assert "fallback" in result["tags"]