"""Collects every v1 endpoint router."""

from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, members, tenants

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(tenants.router)
api_router.include_router(members.router)
