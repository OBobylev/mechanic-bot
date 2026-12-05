"""Создание клиента и визита из Mini App + админский seed."""
import os
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.core.config import settings
from app.db.models import (
    Client,
    PlannedVisit,
    Rule,
    RuleMode,
    Service,
    ServiceType,
    User,
    Vehicle,
)
from app.db.session import get_db
from scripts.seed import seed_for_master

router = APIRouter(prefix="/api", tags=["tma-write"])

DEFAULT_RULES = {
    ServiceType.oil: (RuleMode.both, 10000, 10),
    ServiceType.detailing: (RuleMode.seasonal, None, None),
    ServiceType.anti_corrosion: (RuleMode.interval_months, None, 18),
    ServiceType.wash: (RuleMode.interval_months, None, 3),
}


class NewClient(BaseModel):
    name: str
    phone: Optional[str] = None
    tg_username: Optional[str] = None
    car_make: Optional[str] = None
    car_model: Optional[str] = None
    car_year: Optional[int] = None
    mileage: Optional[int] = None
    # первый сценарий: работа, которую уже выполнили
    service_type: Optional[ServiceType] = None
    done_at: Optional[date] = None
    price: Optional[int] = None
    remind: bool = True


@router.post("/clients/new", status_code=201)
def create_client(
    payload: NewClient,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Мастер добавляет клиента (+ авто + первый визит + правило).

    Возвращает id клиента и рассчитанную дату следующего напоминания.
    """
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(400, "Имя клиента обязательно")

    client = Client(
        owner_id=master.id,
        name=name,
        phone=(payload.phone or "").strip() or None,
        tg_username=(payload.tg_username or "").strip() or None,
    )
    db.add(client)
    db.flush()

    vehicle = None
    if payload.car_make or payload.car_model:
        vehicle = Vehicle(
            client_id=client.id,
            make=(payload.car_make or "—").strip(),
            model=(payload.car_model or "—").strip(),
            year=payload.car_year,
            current_mileage=payload.mileage,
        )
        db.add(vehicle)
        db.flush()

    next_due = None
    if payload.service_type and payload.done_at:
        db.add(
            Service(
                client_id=client.id,
                vehicle_id=vehicle.id if vehicle else None,
                service_type=payload.service_type,
                done_at=payload.done_at,
                mileage=payload.mileage,
                price=payload.price,
            )
        )
        if payload.remind:
            mode, km, months = DEFAULT_RULES[payload.service_type]
            db.add(
                Rule(
                    client_id=client.id,
                    vehicle_id=vehicle.id if vehicle else None,
                    service_type=payload.service_type,
                    mode=mode,
                    interval_km=km,
                    interval_months=months,
                )
            )

    db.commit()

    # Пересчёт: когда «созреет» по умолчанию (для ответа фронту)
    from app.services.rules import next_due_date

    if payload.service_type and payload.done_at and payload.remind:
        mode, km, months = DEFAULT_RULES[payload.service_type]
        rule = Rule(service_type=payload.service_type, mode=mode,
                    interval_km=km, interval_months=months)
        service = Service(service_type=payload.service_type,
                          done_at=payload.done_at, mileage=payload.mileage)
        due = next_due_date(rule, service, date.today())
        next_due = due.isoformat() if due else None

    return {"id": client.id, "name": client.name, "next_due": next_due}


class SeedRequest(BaseModel):
    tg_id: Optional[int] = None


@router.post("/admin/seed", include_in_schema=False)
def admin_seed(
    payload: SeedRequest,
    x_seed_secret: str = Header(default="", alias="X-Seed-Secret"),
    db: Session = Depends(get_db),
) -> dict:
    """Залить демо-клиентов. Защищено заголовком X-Seed-Secret = WEBHOOK_SECRET."""
    if not x_seed_secret or x_seed_secret != settings.webhook_secret:
        raise HTTPException(403, "forbidden")

    if payload.tg_id:
        master = db.query(User).filter_by(tg_user_id=payload.tg_id).first()
    else:
        master = db.query(User).order_by(User.id).first()
    if master is None:
        raise HTTPException(404, "Нет мастеров — сначала /start в боте")

    added = seed_for_master(db, master)
    return {"master": master.name, "tg_id": master.tg_user_id, "added": added}
