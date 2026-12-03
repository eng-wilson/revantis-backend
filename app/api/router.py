from fastapi import APIRouter

from app.api.routes import anp, health, items, pocos

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(items.router)
api_router.include_router(anp.router)
api_router.include_router(pocos.router)
