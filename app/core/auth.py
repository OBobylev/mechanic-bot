"""Проверка Telegram WebApp initData и регистрация мастера."""
import hashlib
import hmac
import json
import time
from typing import Optional
from urllib.parse import parse_qsl

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import User
from app.db.session import SessionLocal


def _check_signature(init_data: str) -> dict:
    """Проверяет подпись initData по алгоритму Telegram (HMAC-SHA256 с секретом бота)."""
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", "")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calc_hash, received_hash):
        raise ValueError("Неверная подпись initData")

    auth_date = int(pairs.get("auth_date", "0"))
    if auth_date and time.time() - auth_date > 86400:
        raise ValueError("initData устарел")

    return json.loads(pairs["user"]) if "user" in pairs else {}


def verify_init_data(init_data: str) -> dict:
    """Возвращает данные пользователя Telegram или бросает ValueError."""
    return _check_signature(init_data)


def try_register_master(tg_user_id: int, name: str, username: Optional[str]) -> None:
    """Создаёт мастера, если его ещё нет."""
    try:
        with SessionLocal() as db:
            user = db.query(User).filter_by(tg_user_id=tg_user_id).first()
            if user is None:
                db.add(User(tg_user_id=tg_user_id, name=name, tg_username=username))
                db.commit()
    except Exception:  # noqa: BLE001 — при /start не роняем бота
        pass
