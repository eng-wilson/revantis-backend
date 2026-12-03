from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.core.db import criar_pool

tags_metadata = [
    {"name": "health", "description": "Verificação de status da aplicação."},
    {"name": "producao", "description": "Produção mensal por poço terrestre (ANP)."},
    {"name": "intervencoes", "description": "Intervenções em poços (ANP)."},
    {"name": "situacao-pocos", "description": "Situação cadastral dos poços (ANP)."},
    {"name": "sondas", "description": "Sondas em operação por período (ANP)."},
    {"name": "codigos-pocos", "description": "Códigos de cadastro dos poços (ANP)."},
    {"name": "pocos", "description": "Série mensal do poço com a curva de declínio de Arps."},
    {"name": "items", "description": "CRUD de exemplo para itens."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.pool = None
    if settings.database_url:
        app.state.pool = criar_pool(settings.database_url)
        await app.state.pool.open(wait=True, timeout=20)
    try:
        yield
    finally:
        if app.state.pool is not None:
            await app.state.pool.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=settings.app_description,
    debug=settings.debug,
    openapi_tags=tags_metadata,
    lifespan=lifespan,
    docs_url="/docs",  # Swagger UI
    redoc_url="/redoc",  # ReDoc
    openapi_url="/openapi.json",
)

origens = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=origens,
    # Credenciais (cookies/Authorization) só passam quando as origens são listadas.
    allow_credentials="*" not in origens,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"message": f"{settings.app_name} está rodando", "docs": "/docs"}
