"""API для Mini App: /api/me, авторизация через Telegram initData."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.schemas import ClientCard, ReminderWithClient
from app.core.auth import verify_init_data
from app.db.models import Client, User, Vehicle, VisitPart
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
    # названия услуг по типам (для показа вместо категорий)
    from app.db.models import ServiceTemplate
    titles = {}
    for t in db.query(ServiceTemplate).filter_by(owner_id=owner_id).order_by(ServiceTemplate.sort_order):
        titles.setdefault(t.service_type, t.title)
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
            title=titles.get(st) if st else None,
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
    reminders = _reminders_payload(db, master.id, horizon_days=365)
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
    """Главный экран: все актуальные напоминания на год вперёд."""
    return _reminders_payload(db, master.id, horizon_days=365)


def _group_plans(plans, parts_by_group=None) -> list:
    """Объединяет услуги одного запланированного визита в одну карточку."""
    if not plans:
        return []
    groups: dict = {}
    for p in plans:
        key = p.visit_group or f"solo-{p.id}"
        groups.setdefault(key, []).append(p)
    out = []
    for key, rows in groups.items():
        rows.sort(key=lambda x: x.id)
        first = rows[0]
        out.append({
            "group": key,
            "id": first.id,                      # id первой услуги (для «визит был»/удаления)
            "planned_for": first.planned_for.isoformat(),
            "slot_note": first.slot_note,
            "notes": first.notes,
            "confirmed": first.confirmed,
            "items": [
                {"id": r.id, "service_type": r.service_type.value, "title": r.title, "price": r.price}
                for r in rows
            ],
            "parts": (parts_by_group or {}).get(key, []),
            "total": sum((r.price or 0) for r in rows)
                     + sum((p["price"] or 0) for p in (parts_by_group or {}).get(key, [])) or None,
        })
    out.sort(key=lambda x: x["planned_for"])
    return out


def _group_visits(services, parts_by_group=None) -> list:
    """Объединяет услуги одного визита (visit_group) в одну запись истории."""
    if not services:
        return []
    groups: dict = {}
    for s in services:
        key = s.visit_group or f"solo-{s.id}"
        groups.setdefault(key, []).append(s)
    out = []
    for key, rows in groups.items():
        rows.sort(key=lambda x: x.id)
        first = rows[0]
        out.append({
            "group": key,
            "done_at": first.done_at.isoformat(),
            "mileage": first.mileage,
            "notes": first.notes,
            "items": [
                {
                    "id": r.id,
                    "service_type": r.service_type.value,
                    "title": r.title,
                    "price": r.price,
                }
                for r in rows
            ],
            "parts": (parts_by_group or {}).get(key, []),
            "total": sum((r.price or 0) for r in rows)
                     + sum((p["price"] or 0) for p in (parts_by_group or {}).get(key, [])) or None,
        })
    out.sort(key=lambda x: x["done_at"], reverse=True)
    return out


@router.get("/my-clients")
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


@router.get("/clients/{client_id}/card")
def client_card(
    client_id: int,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Карточка клиента: данные, авто, история, планы и активные напоминания."""
    client = db.get(Client, client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Клиент не найден")

    today = date.today()
    # Напоминания именно этого клиента (по правилам)
    reminders = [
        r for r in _reminders_payload(db, master.id, horizon_days=365)
        if r.client_id == client.id
    ]

    parts_by_group = {}
    for part in db.query(VisitPart).filter_by(client_id=client.id).all():
        parts_by_group.setdefault(part.visit_group or "", []).append({
            "id": part.id, "name": part.name, "price": part.price,
        })

    return {
        "id": client.id,
        "name": client.name,
        "phone": client.phone,
        "tg_username": client.tg_username,
        "notes": client.notes,
        "vehicles": [
            {
                "id": v.id, "make": v.make, "model": v.model,
                "year": v.year, "plate": v.plate, "current_mileage": v.current_mileage,
            }
            for v in client.vehicles
        ],
        "planned_visits": _group_plans(client.planned_visits, parts_by_group),
        # услуги одного визита отдаём списком внутри группы
        "visits": _group_visits(client.services, parts_by_group),
        "reminders": [r.model_dump(mode="json") for r in reminders],
    }


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    tg_username: Optional[str] = None
    notes: Optional[str] = None
    car_make: Optional[str] = None
    car_model: Optional[str] = None
    car_year: Optional[int] = None
    mileage: Optional[int] = None


@router.patch("/clients/{client_id}")
def update_client(
    client_id: int,
    payload: ClientUpdate,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Редактирование карточки клиента и его авто."""
    client = db.get(Client, client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Клиент не найден")

    data = payload.model_dump(exclude_unset=True)
    for field in ("name", "phone", "tg_username", "notes"):
        if field in data:
            value = data[field]
            if isinstance(value, str):
                value = value.strip() or None
            if field == "name" and not value:
                raise HTTPException(400, "Имя не может быть пустым")
            setattr(client, field, value)

    vehicle = db.query(Vehicle).filter_by(client_id=client.id).first()
    car_fields = ("car_make", "car_model", "car_year", "mileage")
    if any(f in data for f in car_fields):
        if vehicle is None:
            vehicle = Vehicle(client_id=client.id, make="—", model="—")
            db.add(vehicle)
        if data.get("car_make"): vehicle.make = data["car_make"]
        if data.get("car_model"): vehicle.model = data["car_model"]
        if data.get("car_year") is not None: vehicle.year = data["car_year"]
        if data.get("mileage") is not None: vehicle.current_mileage = data["mileage"]

    db.commit()
    db.refresh(client)
    return {"ok": True, "id": client.id}
