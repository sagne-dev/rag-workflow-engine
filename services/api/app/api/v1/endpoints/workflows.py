"""Actions of the organization named in the X-Tenant-ID header, and their settings."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import SelectedTenantActorDep, SessionDep, TenantAccessDep
from app.modules.workflows import configuration
from app.modules.workflows.actions import ActionKey
from app.modules.workflows.drafting import Drafter
from app.modules.workflows.schemas import (
    ActionResponse,
    ActionUpdate,
    DraftRequest,
    DraftResponse,
)

router = APIRouter(prefix="/workflows", tags=["workflows"])


def get_drafter(request: Request) -> Drafter:
    drafter: Drafter = request.app.state.drafter
    return drafter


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


@router.post("/{action}/draft")
def draft_form(
    action: ActionKey,
    body: DraftRequest,
    access: TenantAccessDep,
    drafter: Annotated[Drafter, Depends(get_drafter)],
) -> DraftResponse:
    """Fill in the form from a description, for a person to check and send.

    Nothing is requested or saved. The AI provider receives the description and nothing
    else. It counts as a question and can take a minute.
    """
    return drafter.draft(access, action, body.text)
