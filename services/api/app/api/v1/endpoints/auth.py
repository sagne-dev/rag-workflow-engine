"""The signed-in user."""

from fastapi import APIRouter

from app.api.dependencies import CurrentUserDep
from app.modules.identity.schemas import UserResponse

router = APIRouter(prefix="/auth", tags=["identity"])


@router.get("/me")
def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user, from_attributes=True)
