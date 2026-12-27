from fastapi import APIRouter
from sqlalchemy import select

from eagle_eye.api.deps import CurrentUser, SessionDep
from eagle_eye.api.errors import AppError
from eagle_eye.models import User
from eagle_eye.schemas import LoginRequest, TokenResponse, UserOut
from eagle_eye.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, session: SessionDep) -> TokenResponse:
    user = session.scalar(select(User).where(User.username == body.username))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise AppError("UNAUTHORIZED", "用户名或密码错误", 401)
    token = create_access_token(str(user.id), user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
