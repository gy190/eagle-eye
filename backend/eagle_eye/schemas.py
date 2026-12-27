from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["admin", "user"] = "user"


class UserUpdate(BaseModel):
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


class LimitQuery(BaseModel):
    trade_date: date | None = None
    kind: Literal["up", "down", "consecutive", "broken"] | None = None
    board: str | None = None
    industry: str | None = None
    concept: str | None = None
    is_st: bool | None = None
    min_boards: int | None = None
    min_mv: float | None = None
    max_mv: float | None = None
    min_amount: float | None = None
    max_amount: float | None = None
    min_turnover: float | None = None
    max_turnover: float | None = None
    min_volume_ratio: float | None = None
    max_volume_ratio: float | None = None
    min_price: float | None = None
    max_price: float | None = None
    min_list_days: int | None = None
    keyword: str | None = None
    sort_by: str = "consecutive_boards"
    order: Literal["asc", "desc"] = "desc"
    page: int = 1
    page_size: int = 50
