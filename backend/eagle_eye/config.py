from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")
    db_path: Path = Path("./data/eagle_eye.db")
    jwt_secret: str = "change-me-to-a-long-random-string"
    admin_username: str = "admin"
    admin_password: str = "admin123"
    frontend_dist: Path = _REPO_ROOT / "frontend" / "dist"
    tz: str = "Asia/Shanghai"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
