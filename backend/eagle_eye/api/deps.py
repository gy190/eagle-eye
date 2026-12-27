from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from eagle_eye.api.errors import AppError
from eagle_eye.db import get_session
from eagle_eye.models import User
from eagle_eye.security import decode_token

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    if creds is None:
        raise AppError("UNAUTHORIZED", "未登录或登录已过期", 401)
    try:
        payload = decode_token(creds.credentials)
        user_id = int(payload["sub"])
    except (ValueError, KeyError, TypeError):
        raise AppError("UNAUTHORIZED", "未登录或登录已过期", 401)
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError("UNAUTHORIZED", "用户不存在或已停用", 401)
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != "admin":
        raise AppError("FORBIDDEN", "需要管理员权限", 403)
    return user


SessionDep = Annotated[Session, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
