"""HTTP endpoints for health checks and reading-note triage."""

from fastapi import APIRouter, Depends, HTTPException, Request

from devtriage.config import settings
from devtriage.schema.triage_dto import (
    HealthResponseDTO,
    TriageRequestDTO,
    TriageResponseDTO,
)
from devtriage.services.triage_service import TriageService

router = APIRouter()


def get_triage_service(request: Request) -> TriageService:
    """Inject TriageService wired to the lifespan-managed httpx.AsyncClient."""
    http_client = request.app.state.http_client
    return TriageService(settings=settings, http_client=http_client)


@router.get("/health", response_model=HealthResponseDTO)
async def health() -> HealthResponseDTO:
    """Liveness endpoint for monitoring and container healthchecks."""
    return HealthResponseDTO(
        status="ok",
        service=settings.service_name,
        ollama_model=settings.ollama_model,
    )


@router.post("/predict", response_model=TriageResponseDTO)
async def predict(
    req: TriageRequestDTO,
    service: TriageService = Depends(get_triage_service),
) -> TriageResponseDTO:
    """Triage a reading item using rules and optional resilient Ollama summarization."""
    if not req.title.strip() or not req.notes.strip():
        raise HTTPException(status_code=400, detail="Title and notes cannot be blank.")
    return await service.triage(req)