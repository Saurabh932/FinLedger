from fastapi import APIRouter

from app.api.v1.endpoints import accounts, analytics, auth, health, transactions

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(analytics.router)
api_router.include_router(transactions.router)