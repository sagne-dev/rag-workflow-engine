"""Actions of the organization named in the X-Tenant-ID header, and their settings."""

from fastapi import APIRouter

from app.api.dependencies import SelectedTenantActorDep, SessionDep
from app.modules.workflows import configuration
from app.modules.workflows.actions import ActionKey
from app.modules.workflows.schemas import ActionResponse, ActionUpdate

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("")
def list_actions(session: SessionDep, actor: SelectedTenantActorDep) -> list[ActionResponse]:
    """Everything that can be requested. The list itself is part of the application."""
    return configuration.list_actions(session, actor)


@router.patch("/{action}")
def update_action(
    action: ActionKey, data: ActionUpdate, session: SessionDep, actor: SelectedTenantActorDep
) -> ActionResponse:
    """Choose where an action leads, and as an owner who approves it.

    Only an owner who is the organization's single member can do without approval. It is
    needed again as soon as somebody joins.
    """
    return configuration.update_action(session, actor, action, data)
