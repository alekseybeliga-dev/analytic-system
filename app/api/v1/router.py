from fastapi import APIRouter

from app.api.v1 import analytics, integrations, products

api_router = APIRouter()
api_router.include_router(integrations.router)
api_router.include_router(products.router)
api_router.include_router(analytics.router)
