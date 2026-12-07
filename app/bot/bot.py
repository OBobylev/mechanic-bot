"""Telegram-бот: вебхук, /start, кнопка Mini App."""
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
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
    from app.db.models import User
    from app.services.reset import delete_clients

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await message.answer("Сначала нажмите /start.")
            return
        stats = delete_clients(db, master, mode="demo")

    await message.answer(
        f"Готово 🧹 Удалено демо-клиентов: <b>{stats['clients']}</b>.\n"
        "Ваши собственные клиенты не затронуты.",
        reply_markup=build_webapp_keyboard(),
    )


@router.message(Command("reset"))
async def on_reset(message: Message) -> None:
    """Полный сброс базы мастера (клиенты, визиты, напоминания). С подтверждением."""
    user = message.from_user
    if user is None:
        return
    if user.id not in settings.admins:
        await message.answer("Команда недоступна.")
        return

    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import count_clients

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await message.answer("Сначала нажмите /start.")
            return
        count = count_clients(db, master)

    if count == 0:
        await message.answer("База уже пустая — удалять нечего.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить всё", callback_data="reset:yes"),
        InlineKeyboardButton(text="Отмена", callback_data="reset:no"),
    ]])
    await message.answer(
        f"⚠️ Удалить <b>всю базу</b>?\n\n"
        f"Клиентов: <b>{count}</b> — вместе с автомобилями, визитами и планами.\n"
        f"Услуги и правила напоминаний сохранятся.\n\nЭто необратимо.",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("reset:"))
async def on_reset_confirm(callback: CallbackQuery) -> None:
    user = callback.from_user
    action = callback.data.split(":", 1)[1]
    await callback.answer()

    if action != "yes":
        await callback.message.edit_text("Отменено — база не тронута.")
        return

    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import delete_clients

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await callback.message.edit_text("Мастер не найден.")
            return
        stats = delete_clients(db, master, mode="all")

    await callback.message.edit_text(
        f"Готово 🧹 База очищена. Удалено клиентов: <b>{stats['clients']}</b>, "
        f"визитов: {stats['services']}, планов: {stats['planned']}. Услуги сохранены.\n"
        "Можно начинать заново.",
        reply_markup=build_webapp_keyboard(),
    )



@router.message(Command("clearmine"))
async def on_clear_mine(message: Message) -> None:
    """Удаляет клиентов, введённых мастером вручную (демо-клиенты остаются)."""
    user = message.from_user
    if user is None or user.id not in settings.admins:
        await message.answer("Команда недоступна.")
        return
    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import count_clients

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await message.answer("Сначала нажмите /start.")
            return
        n = count_clients(db, master, mode="custom")

    if n == 0:
        await message.answer("Клиентов, добавленных вручную, нет.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить", callback_data="clearmine:yes"),
        InlineKeyboardButton(text="Отмена", callback_data="clearmine:no"),
    ]])
    await message.answer(
        f"Удалить клиентов, добавленных вручную: <b>{n}</b>?\n"
        "Демо-клиенты из /seed останутся. Действие необратимо.",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("clearmine:"))
async def on_clear_mine_confirm(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.data.split(":", 1)[1] != "yes":
        await callback.message.edit_text("Отменено.")
        return
    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import delete_clients

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=callback.from_user.id).first()
        if master is None:
            await callback.message.edit_text("Мастер не найден.")
            return
        stats = delete_clients(db, master, mode="custom")
    await callback.message.edit_text(
        f"Готово. Удалено клиентов: <b>{stats['clients']}</b>.",
        reply_markup=build_webapp_keyboard(),
    )


@router.message(Command("clearservices"))
async def on_clear_services(message: Message) -> None:
    """Удаляет услуги, добавленные вручную (каталог остаётся)."""
    user = message.from_user
    if user is None or user.id not in settings.admins:
        await message.answer("Команда недоступна.")
        return
    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import count_custom_services

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=user.id).first()
        if master is None:
            await message.answer("Сначала нажмите /start.")
            return
        n = count_custom_services(db, master)

    if n == 0:
        await message.answer("Услуг, добавленных вручную, нет.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить", callback_data="clearservices:yes"),
        InlineKeyboardButton(text="Отмена", callback_data="clearservices:no"),
    ]])
    await message.answer(
        f"Удалить услуги, добавленные вручную: <b>{n}</b>?\n"
        "Базовый каталог останется. Действие необратимо.",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("clearservices:"))
async def on_clear_services_confirm(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.data.split(":", 1)[1] != "yes":
        await callback.message.edit_text("Отменено.")
        return
    from app.db.session import SessionLocal
    from app.db.models import User
    from app.services.reset import delete_custom_services

    with SessionLocal() as db:
        master = db.query(User).filter_by(tg_user_id=callback.from_user.id).first()
        if master is None:
            await callback.message.edit_text("Мастер не найден.")
            return
        n = delete_custom_services(db, master)
    await callback.message.edit_text(
        f"Готово. Удалено услуг: <b>{n}</b>.",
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
    """Один общий диспетчер: роутер можно подключить только к одному родителю."""
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = Dispatcher()
        _dispatcher.include_router(router)
    return _dispatcher


_dispatcher: Optional[Dispatcher] = None
_bot: Optional[Bot] = None


def get_bot() -> Bot:
    """Единственный экземпляр Bot на процесс (сессию не закрываем между апдейтами)."""
    global _bot
    if _bot is None:
        _bot = build_bot()
    return _bot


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
