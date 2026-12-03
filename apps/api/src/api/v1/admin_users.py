"""Admin user onboarding: invite managers, operators and salespeople; list users."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import RoleChecker
from src.database import get_db
from src.models.user import User, UserRole
from src.schemas.admin_users import UserInviteIn, UserInviteOut, UserOut
from src.services.user_admin import InviteError, invite_user, list_users

router = APIRouter(prefix="/admin/users", tags=["Admin users"])
require_user_admin = RoleChecker([UserRole.SUPER_ADMIN, UserRole.BRAND_ADMIN])


@router.get("", response_model=list[UserOut])
async def get_users(
    db: AsyncSession = Depends(get_db), actor: User = Depends(require_user_admin)
):
    return await list_users(db, actor)


@router.post("", response_model=UserInviteOut, status_code=status.HTTP_201_CREATED)
async def post_invite(
    body: UserInviteIn,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_user_admin),
):
    try:
        user, temporary = await invite_user(
            db,
            actor,
            email=body.email,
            full_name=body.full_name.strip(),
            role=body.role,
            brand_id=body.brand_id,
            store_id=body.store_id,
            salesperson_id=body.salesperson_id,
        )
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except InviteError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return UserInviteOut(
        user=UserOut.model_validate(user, from_attributes=True),
        temporary_password=temporary,
    )
