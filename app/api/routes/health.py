from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str


@router.get("", response_model=HealthResponse, summary="Verifica a saúde da API")
async def health_check() -> HealthResponse:
    """Retorna o status da aplicação e a versão atual."""
    return HealthResponse(status="ok", version=settings.app_version)
