"""Collects every v1 endpoint router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    chat,
    conversations,
    documents,
    health,
    integrations,
    invitations,
    members,
    search,
    tenants,
    usage,
    workflow_runs,
    workflows,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(tenants.router)
api_router.include_router(members.router)
api_router.include_router(invitations.router)
api_router.include_router(invitations.accept_router)
api_router.include_router(documents.router)
api_router.include_router(search.router)
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(workflows.router)
api_router.include_router(workflow_runs.router)
api_router.include_router(integrations.router)
api_router.include_router(usage.router)
