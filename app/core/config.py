"""Настройки приложения. Читаются из переменных окружения / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Бот
    bot_token: str = "123456:replace-me"
    webhook_secret: str = "change-me"
    public_base_url: str = "http://localhost:8000"

    # Приложение
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    # База
    database_url: str = "sqlite:///./app.db"

    # TMA
    tma_url: str = "http://localhost:8000/webapp/"

    # Кому разрешена команда /seed (tg_user_id через запятую)
    admin_tg_ids: str = ""

    @property
    def admins(self) -> set:
        return {int(x) for x in self.admin_tg_ids.replace(" ", "").split(",") if x}

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
