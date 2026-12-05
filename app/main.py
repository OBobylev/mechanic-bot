"""Сборка FastAPI-приложения."""
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.api.crm import router as crm_router

app = FastAPI(
    title="Механик — напоминания для самозанятых",
    version="0.1.0",
    docs_url="/docs" if not settings.is_prod else None,
)

app.include_router(crm_router)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Проверка живости. Используется хостингом и мониторингом."""
    return {"status": "ok", "env": settings.app_env}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url=settings.tma_url)
