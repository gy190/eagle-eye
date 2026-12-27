from fastapi import APIRouter
from sqlalchemy import select

from eagle_eye.api.deps import AdminUser, SessionDep
from eagle_eye.api.errors import AppError
from eagle_eye.models import User
from eagle_eye.schemas import UserCreate, UserOut, UserUpdate
from eagle_eye.security import hash_password

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(session: SessionDep, _admin: AdminUser) -> list[UserOut]:
    users = session.scalars(select(User).order_by(User.id)).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, session: SessionDep, _admin: AdminUser) -> UserOut:
    if session.scalar(select(User).where(User.username == body.username)) is not None:
        raise AppError("CONFLICT", "用户名已存在", 409)
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, session: SessionDep, _admin: AdminUser) -> UserOut:
    user = session.get(User, user_id)
    if user is None:
        raise AppError("NOT_FOUND", "用户不存在", 404)
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = hash_password(body.password)
    session.commit()
    session.refresh(user)
    return UserOut.model_validate(user)
