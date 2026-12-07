"""Сборка FastAPI-приложения."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from aiogram.types import Update
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.crm import router as crm_router
from app.api.tma import router as tma_router
from app.api.templates import router as templates_router
from app.api.calendar import router as calendar_router
from app.api.write import router as write_router
from app.bot.bot import bot_webhook_lifespan
from app.core.config import settings

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)



@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Схема и миграции при старте — работает независимо от startCommand на хостинге
    try:
        from app.db import init_db, migrate

        init_db.main()
        migrate.run()
    except Exception as exc:  # noqa: BLE001 — не блокируем старт, но логируем
        log.exception("Миграции при старте не применились: %s", exc)

    async with bot_webhook_lifespan():
        yield


app = FastAPI(
    title="Механик — напоминания для самозанятых",
    version="0.2.0",
    docs_url="/docs" if not settings.is_prod else None,
    lifespan=lifespan,
)

app.include_router(tma_router)
app.include_router(templates_router)
app.include_router(calendar_router)
app.include_router(write_router)
app.include_router(crm_router)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Проверка живости — используется Render и мониторингом."""
    return {"status": "ok", "env": settings.app_env}


@app.post("/webhook/{secret}", include_in_schema=False)
async def telegram_webhook(secret: str, request: Request) -> dict:
    """Приём update от Telegram. Проверяет секрет в пути и заголовке."""
    if secret != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="forbidden")
    tg_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if tg_secret != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="forbidden")

    # Единственные бот и диспетчер на процесс (Router нельзя прикреплять дважды).
    # Создаются лениво внутри работающего event loop (а не на импорте модуля).
    from app.bot.bot import get_bot, build_dispatcher

    bot = get_bot()
    dp = build_dispatcher()
    update = Update.model_validate(await request.json(), context={"bot": bot})
    try:
        await dp.feed_update(bot, update)
    except Exception as exc:  # noqa: BLE001 — не отдаём Telegram 500 на ошибках хендлеров
        log.exception("Ошибка обработки update %s: %s", update.update_id, exc)
    # Всегда 200: иначе Telegram будет повторять апдейт бесконечно.
    return {"ok": True}


# TMA-фронт: статика из app/webapp (последняя точка, чтобы не перекрывать /api)
WEBAPP_DIR = Path(__file__).parent / "webapp"


class NoCacheStaticFiles(StaticFiles):
    """Отдаёт TMA с запретом кэширования — иначе Telegram/браузер держат старый HTML."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response


if WEBAPP_DIR.exists():
    app.mount("/webapp", NoCacheStaticFiles(directory=str(WEBAPP_DIR), html=True), name="webapp")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/webapp/")
