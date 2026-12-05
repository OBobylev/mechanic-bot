"""API для Mini App: /api/me, авторизация через Telegram initData."""
from datetime import date
from typing import List

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import ClientCard, ReminderWithClient
from app.core.auth import verify_init_data
from app.db.models import Client, User
from app.db.session import get_db
from app.services.rules import due_reminders

router = APIRouter(prefix="/api", tags=["tma"])


def current_master(
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> User:
    """Мастер из Telegram initData: 'Authorization: tma <initData>'."""
    if not authorization.startswith("tma "):
        raise HTTPException(401, "Нет initData")
    init_data = authorization[4:].strip()
    try:
        tg_user = verify_init_data(init_data)
    except ValueError as exc:
        raise HTTPException(401, str(exc)) from exc

    tg_id = int(tg_user["id"])
    user = db.query(User).filter_by(tg_user_id=tg_id).first()
    if user is None:
        user = User(
            tg_user_id=tg_id,
            name=" ".join(filter(None, [tg_user.get("first_name"), tg_user.get("last_name")]))
            or tg_user.get("username")
            or "Мастер",
            tg_username=tg_user.get("username"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _reminders_payload(db: Session, owner_id: int, horizon_days: int = 30) -> List[ReminderWithClient]:
    rows = due_reminders(db, owner_id=owner_id, horizon_days=horizon_days)
    today = date.today()
    return [
        ReminderWithClient(
            id=r.id,
            client_id=c.id,
            due_at=r.due_at,
            status=r.status,
            message_text=r.message_text,
            sent_at=r.sent_at,
            client_name=c.name,
            service_type=st,
            days_overdue=(today - r.due_at).days,
        )
        for r, c, st in rows
    ]


@router.get("/me")
def me(
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Профиль мастера + счётчики для шапки приложения."""
    clients = db.query(Client).filter_by(owner_id=master.id).all()
    reminders = _reminders_payload(db, master.id, horizon_days=30)
    due = [r for r in reminders if r.days_overdue >= 0]
    soon = [r for r in reminders if r.days_overdue < 0]
    return {
        "name": master.name,
        "tg_username": master.tg_username,
        "clients_count": len(clients),
        "today": date.today().isoformat(),
        "due_count": len(due),
        "soon_count": len(soon),
    }


@router.get("/home", response_model=List[ReminderWithClient])
def home(
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> List[ReminderWithClient]:
    """Главный экран: созревшие и ближайшие напоминания (до 30 дней вперёд)."""
    return _reminders_payload(db, master.id, horizon_days=30)


@router.get("/clients/mine")
def my_clients(
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> List[dict]:
    clients = db.query(Client).filter_by(owner_id=master.id).order_by(Client.name).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone,
            "tg_username": c.tg_username,
        }
        for c in clients
    ]


@router.get("/clients/{client_id}/card", response_model=ClientCard)
def client_card(
    client_id: int,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> Client:
    client = db.get(Client, client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Клиент не найден")
    return client
