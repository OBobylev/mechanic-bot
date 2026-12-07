"""Создание клиента и визита из Mini App + админский seed."""
import uuid
import os
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.core.config import settings
from app.db.models import (
    Client,
    MessageLog,
    VisitPart,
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
    ServiceType.oil: (RuleMode.both, 10000, 12),
    ServiceType.filters: (RuleMode.interval_km, 15000, None),
    ServiceType.brakes: (RuleMode.interval_km, 40000, None),
    ServiceType.tires: (RuleMode.seasonal, None, None),
    ServiceType.fluids: (RuleMode.interval_months, None, 24),
    ServiceType.spark_plugs: (RuleMode.interval_km, 30000, None),
    ServiceType.timing: (RuleMode.interval_km, 90000, None),
    ServiceType.battery: (RuleMode.interval_months, None, 12),
    ServiceType.suspension: (RuleMode.interval_km, 80000, None),
    ServiceType.diagnostics: (RuleMode.interval_months, None, 12),
    ServiceType.inspection: (RuleMode.both, 15000, 12),
    ServiceType.climate: (RuleMode.interval_months, None, 24),
    ServiceType.transmission: (RuleMode.interval_km, 60000, None),
    ServiceType.engine: (RuleMode.interval_km, 40000, None),
    ServiceType.steering: (RuleMode.interval_km, 80000, None),
    ServiceType.alignment: (RuleMode.interval_km, 20000, 12),
    ServiceType.detailing: (RuleMode.seasonal, None, None),
    ServiceType.wash: (RuleMode.seasonal, None, None),
    ServiceType.polish: (RuleMode.interval_months, None, 12),
    ServiceType.ceramic: (RuleMode.interval_months, None, 24),
    ServiceType.interior: (RuleMode.interval_months, None, 12),
    ServiceType.headlights: (RuleMode.interval_months, None, 12),
    ServiceType.anti_corrosion: (RuleMode.interval_months, None, 18),
}


class PartIn(BaseModel):
    name: str
    price: Optional[int] = None


class ClientServiceIn(BaseModel):
    service_type: ServiceType
    price: Optional[int] = None
    title: Optional[str] = None


class NewClient(BaseModel):
    name: str
    phone: Optional[str] = None
    tg_username: Optional[str] = None
    car_make: Optional[str] = None
    car_model: Optional[str] = None
    car_year: Optional[int] = None
    mileage: Optional[int] = None
    # работы, которые уже выполнили (одна или несколько)
    services: List[ClientServiceIn] = []
    parts: List[PartIn] = []
    service_type: Optional[ServiceType] = None   # старый одиночный вариан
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

    # Собираем список услуг: новый формат (services[]) + совместимость с одиночным
    selected = [(svc.service_type, svc.price, svc.title) for svc in (payload.services or [])]
    if payload.service_type and not selected:
        selected = [(payload.service_type, payload.price, None)]

    from app.services.rules import next_due_date

    next_dues = []
    visit_group = str(uuid.uuid4())
    for stype, price, stitle in selected:
        mode, km, months = DEFAULT_RULES[stype]
        db.add(
            Service(
                client_id=client.id,
                vehicle_id=vehicle.id if vehicle else None,
                visit_group=visit_group,
                service_type=stype,
                title=stitle,
                done_at=payload.done_at or date.today(),
                mileage=payload.mileage,
                price=price,
            )
        )
        if payload.remind:
            rule = Rule(
                client_id=client.id,
                vehicle_id=vehicle.id if vehicle else None,
                service_type=stype,
                mode=mode, interval_km=km, interval_months=months,
            )
            db.add(rule)
            svc_for_calc = Service(
                service_type=stype, done_at=payload.done_at or date.today(),
                mileage=payload.mileage,
            )
            due = next_due_date(rule, svc_for_calc, date.today())
            if due:
                next_dues.append(due)

    _save_parts(db, client.id, visit_group, payload.parts)
    db.commit()

    next_due = min(next_dues).isoformat() if next_dues else None
    return {"id": client.id, "name": client.name, "next_due": next_due}


def _save_parts(db: Session, client_id: int, visit_group: str, parts: List[PartIn]) -> None:
    for part in (parts or []):
        name = (part.name or "").strip()
        if not name:
            continue
        db.add(VisitPart(client_id=client_id, visit_group=visit_group,
                         name=name, price=part.price))


def _upsert_rule(db: Session, client: Client, vehicle: Optional[Vehicle], stype: ServiceType) -> Optional[date]:
    """Создаёт/обновляет правило и возвращает дату следующего напоминания."""
    from app.services.rules import next_due_date

    mode, km, months = DEFAULT_RULES[stype]
    rule = db.query(Rule).filter_by(client_id=client.id, service_type=stype).first()
    if rule is None:
        rule = Rule(client_id=client.id, vehicle_id=vehicle.id if vehicle else None,
                    service_type=stype)
        db.add(rule)
    rule.mode, rule.interval_km, rule.interval_months = mode, km, months
    last = (
        db.query(Service).filter_by(client_id=client.id, service_type=stype)
        .order_by(Service.done_at.desc()).first()
    )
    db.commit()
    due = next_due_date(rule, last, date.today())
    return due


class NewVisit(BaseModel):
    # одна или несколько услуг за визит: [{"service_type": "...", "price": 3500}]
    services: List[ClientServiceIn] = []
    service_type: Optional[ServiceType] = None   # совместимость со старым форматом
    done_at: Optional[date] = None
    mileage: Optional[int] = None
    price: Optional[int] = None
    notes: Optional[str] = None
    parts: List[PartIn] = []
    remind: bool = True

    def items(self) -> List[ClientServiceIn]:
        """Нормализованный список услуг с ценами."""
        out = [x for x in (self.services or [])]
        if not out and self.service_type:
            out = [ClientServiceIn(service_type=self.service_type, price=self.price)]
        if not out:
            out = [ClientServiceIn(service_type=ServiceType.oil)]
        return out


@router.post("/clients/{client_id}/visits", status_code=201)
def add_visit(
    client_id: int,
    payload: NewVisit,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Добавить визит (одна или несколько услуг).

    Сегодня/будущая дата — планы; прошедшая — факты с пересчётом напоминаний.
    """
    client = db.get(Client, client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Клиент не найден")

    vehicle = db.query(Vehicle).filter_by(client_id=client.id).first()
    done_at = payload.done_at or date.today()
    items = payload.items()

    # Сегодня и позже → планы
    if done_at >= date.today():
        plan_group = str(uuid.uuid4())
        for svc in items:
            db.add(PlannedVisit(
                client_id=client.id,
                visit_group=plan_group,
                title=svc.title,
                service_type=svc.service_type,
                planned_for=done_at,
                slot_note=(payload.notes or None)[:120] if payload.notes else None,
                notes=payload.notes or None,
                price=svc.price,
                confirmed=False,
            ))
        _save_parts(db, client.id, plan_group, payload.parts)
        db.commit()
        return {"ok": True, "planned": True, "next_due": None}

    # Прошедшая дата → факты (все услуги одного запроса = один визит)
    visit_group = str(uuid.uuid4())
    for svc in items:
        db.add(Service(
            visit_group=visit_group,
            client_id=client.id,
            vehicle_id=vehicle.id if vehicle else None,
            service_type=svc.service_type,
            title=svc.title,
            done_at=done_at,
            mileage=payload.mileage,
            price=svc.price,
            notes=payload.notes,
        ))
    if vehicle and payload.mileage:
        vehicle.current_mileage = payload.mileage
    _save_parts(db, client.id, visit_group, payload.parts)
    db.commit()

    next_dues = []
    if payload.remind:
        for svc in items:
            due = _upsert_rule(db, client, vehicle, svc.service_type)
            if due:
                next_dues.append(due.isoformat())
    return {"ok": True, "next_due": (next_dues[0] if next_dues else None), "next_dues": next_dues}


@router.post("/planned/{visit_id}/done", status_code=200)
def planned_done(
    visit_id: int,
    payload: NewVisit,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Пометить планируемый визит состоявшимся: создаёт fact-визит и убирает план."""
    planned = db.get(PlannedVisit, visit_id)
    if not planned:
        raise HTTPException(404, "Визит не найден")
    client = db.get(Client, planned.client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Визит не найден")

    vehicle = db.query(Vehicle).filter_by(client_id=client.id).first()
    done_at = payload.done_at or date.today()
    items = payload.items()

    visit_group = str(uuid.uuid4())
    for svc in items:
        db.add(Service(
            visit_group=visit_group,
            client_id=client.id,
            vehicle_id=vehicle.id if vehicle else None,
            service_type=svc.service_type,
            title=svc.title or planned.title,
            done_at=done_at,
            mileage=payload.mileage,
            price=svc.price,
            notes=payload.notes or planned.notes,
        ))
    if vehicle and payload.mileage:
        vehicle.current_mileage = payload.mileage
    # переносим запчасти плана (или берём из формы)
    if payload.parts:
        _save_parts(db, client.id, visit_group, payload.parts)
    elif planned.visit_group:
        for part in db.query(VisitPart).filter_by(visit_group=planned.visit_group).all():
            db.add(VisitPart(client_id=client.id, visit_group=visit_group,
                             name=part.name, price=part.price))
    # удаляем все услуги этого запланированного визита (одна группа)
    if planned.visit_group:
        db.query(PlannedVisit).filter(PlannedVisit.visit_group == planned.visit_group).delete(synchronize_session=False)
    else:
        db.delete(planned)
    db.commit()

    next_dues = []
    if payload.remind:
        for svc in items:
            due = _upsert_rule(db, client, vehicle, svc.service_type)
            if due:
                next_dues.append(due.isoformat())
    return {"ok": True, "next_due": (next_dues[0] if next_dues else None), "next_dues": next_dues}


@router.delete("/planned/{visit_id}", status_code=204)
def delete_planned(
    visit_id: int,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> None:
    """Удалить планируемый визит (отменить напоминание)."""
    planned = db.get(PlannedVisit, visit_id)
    if not planned:
        raise HTTPException(404, "Визит не найден")
    client = db.get(Client, planned.client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Визит не найден")
    if planned.visit_group:
        db.query(PlannedVisit).filter(PlannedVisit.visit_group == planned.visit_group).delete(synchronize_session=False)
    else:
        db.delete(planned)
    db.commit()


class ReminderMessage(BaseModel):
    client_id: int
    service_type: Optional[ServiceType] = None
    message: str


@router.post("/reminders/message")
def send_reminder_message(
    payload: ReminderMessage,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """Отправить напоминание клиенту.

    Если у клиента есть Telegram-ник — доставка через бота (через прокси-MCP
    или лог), иначе возвращаем флаг «скопируйте вручную».
    """
    client = db.get(Client, payload.client_id)
    if not client or client.owner_id != master.id:
        raise HTTPException(404, "Клиент не найден")

    text = (payload.message or "").strip()
    if not text:
        raise HTTPException(400, "Пустое сообщение")

    db.add(MessageLog(client_id=client.id, text=text, channel="telegram"))
    db.commit()

    if client.tg_username:
        # Доставку в настоящем Telegram выполняет отдельный воркер/бот.
        # Здесь фиксируем факт и возвращаем, что можно отправлять в чат.
        return {"ok": True, "channel": "telegram", "tg_username": client.tg_username,
                "message": text, "action": "send_to_chat"}
    return {"ok": True, "channel": "copy", "message": text, "action": "copy"}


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
