"""Telegram-бот: вебхук, /start, кнопка Mini App."""
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

from app.core.auth import try_register_master
from app.core.config import settings

log = logging.getLogger(__name__)

router = Router()


def build_webapp_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📱 Открыть приложение",
                    web_app=WebAppInfo(url=settings.tma_url),
                )
            ]
        ]
    )


@router.message(CommandStart())
async def on_start(message: Message) -> None:
    if message.from_user:
        try_register_master(
            tg_user_id=message.from_user.id,
            name=message.from_user.full_name,
            username=message.from_user.username,
        )
    await message.answer(
        "Здравствуйте! Это ваш помощник по клиентам.\n\n"
        "Ведите базу в приложении — а я утром напомню, кому пора на визит: "
        "замена масла, детейлинг, антикор.",
        reply_markup=build_webapp_keyboard(),
    )


@router.message(Command("seed"))
async def on_seed(message: Message) -> None:
    """Заливает демо-клиентов администратору. Доступ: ADMIN_TG_IDS."""
    user = message.from_user
    if user is None:
        return
    if user.id not in settings.admins:
        await message.answer("Команда недоступна.")
        return

    from app.db.session import SessionLocal
    from app.db.models import User
    from scripts.seed import seed_for_master

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            master = User(tg_user_id=user.id, name=user.full_name, tg_username=user.username)
            db.add(master)
            db.commit()
            db.refresh(master)
        added = seed_for_master(db, master)

    await message.answer(
        f"Готово ✅ Добавлено клиентов: <b>{added}</b>.\n"
        "Откройте приложение — данные уже там.",
        reply_markup=build_webapp_keyboard(),
    )


@router.message(Command("cleardemo"))
async def on_clear_demo(message: Message) -> None:
    """Удаляет только демо-клиентов (залитых /seed), реальных не трогает."""
    user = message.from_user
    if user is None:
        return
    if user.id not in settings.admins:
        await message.answer("Команда недоступна.")
        return

    from app.db.session import SessionLocal
    from app.db.models import Client, User

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await message.answer("Сначала нажмите /start.")
            return
        demo = db.query(Client).filter_by(owner_id=master.id, is_demo=True).all()
        count = len(demo)
        for c in demo:
            db.delete(c)  # каскадно удаляет авто, визиты, планы, правила
        db.commit()

    await message.answer(
        f"Готово 🧹 Удалено демо-клиентов: <b>{count}</b>.\n"
        "Ваши собственные клиенты не затронуты.",
        reply_markup=build_webapp_keyboard(),
    )


@router.message(F.web_app_data)
async def on_webapp_data(message: Message) -> None:
    await message.answer("Принято 👍")


def build_bot() -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    return dp


@asynccontextmanager
async def bot_webhook_lifespan() -> AsyncIterator[None]:
    """Регистрирует вебхук в Telegram в фоне — не блокирует старт приложения."""
    if settings.bot_token.startswith("123456:"):
        log.warning("BOT_TOKEN не задан — бот выключен")
        yield
        return

    async def _register() -> None:
        bot = build_bot()
        base = settings.public_base_url.rstrip("/")
        webhook_url = f"{base}/webhook/{settings.webhook_secret}"
        for attempt in range(1, 4):
            try:
                await bot.set_webhook(
                    webhook_url,
                    drop_pending_updates=True,
                    secret_token=settings.webhook_secret,
                )
                try:
                    await bot.set_chat_menu_button(
                        menu_button=MenuButtonWebApp(
                            text="Приложение", web_app=WebAppInfo(url=settings.tma_url)
                        )
                    )
                except Exception as exc:  # noqa: BLE001
                    log.warning("Не удалось установить menu button: %s", exc)
                log.info("Вебхук установлен: %s", webhook_url)
                return
            except Exception as exc:  # noqa: BLE001 — сеть/Telegram
                log.warning("Попытка %s регистрации вебхука не удалась: %s", attempt, exc)
                await asyncio.sleep(3 * attempt)
            finally:
                await bot.session.close()
        log.error("Не удалось зарегистрировать вебхук после 3 попыток")

    task = asyncio.create_task(_register())
    try:
        yield
    finally:
        task.cancel()
