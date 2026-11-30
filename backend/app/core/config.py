from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://nestedner:nestedner@localhost:5432/nestedner"
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 60 * 24 * 7
    cors_origins: list[str] = ["http://localhost:5173"]

    # Development only: requests without a token act as this user (created on first use).
    # The frontend has no login screen yet. Leave empty in any shared deployment.
    dev_user_email: str | None = None
    dev_user_name: str = "Dev Owner"

    # oppaWord entry point, "package.module:function". The function takes one sentence
    # string and returns a list of tokens (or one space-separated string).
    oppaword_entrypoint: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
