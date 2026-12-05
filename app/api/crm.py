"""API CRM: клиенты, визиты, планируемые визиты, напоминания."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.schemas import (
    ClientCard,
    ClientCreate,
    ClientListItem,
    PlannedVisitOut,
    ReminderOut,
    ReminderWithClient,
    ServiceCreate,
    ServiceOut,
)
from app.db.models import Client, PlannedVisit, Reminder, ReminderStatus, Service, User
from app.db.session import get_db
from app.services.rules import due_reminders

router = APIRouter(prefix="/api", tags=["crm"])


def current_owner(tg_user_id: int = Query(..., description="tg id мастера (до этапа auth)"),
                  db: Session = Depends(get_db)) -> User:
    """Временно: мастер по tg_user_id из query. На этапе 4 заменится на initData."""
    user = db.query(User).filter_by(tg_user_id=tg_user_id).first()
    if not user:
        raise HTTPException(401, "Мастер не найден")
    return user


@router.get("/clients", response_model=List[ClientListItem])
def list_clients(
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> List[Client]:
    return (
        db.query(Client)
        .filter_by(owner_id=owner.id)
        .order_by(Client.name)
        .all()
    )


@router.post("/clients", response_model=ClientCard, status_code=201)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> Client:
    client = Client(owner_id=owner.id, **payload.model_dump())
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/clients/{client_id}", response_model=ClientCard)
def get_client(
    client_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> Client:
    client = db.get(Client, client_id)
    if not client or client.owner_id != owner.id:
        raise HTTPException(404, "Клиент не найден")
    return client


@router.get("/clients/{client_id}/services", response_model=List[ServiceOut])
def client_services(
    client_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> List[Service]:
    client = db.get(Client, client_id)
    if not client or client.owner_id != owner.id:
        raise HTTPException(404, "Клиент не найден")
    return (
        db.query(Service)
        .filter_by(client_id=client.id)
        .order_by(Service.done_at.desc())
        .all()
    )


@router.post("/clients/{client_id}/services", response_model=ServiceOut, status_code=201)
def add_service(
    client_id: int,
    payload: ServiceCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> Service:
    client = db.get(Client, client_id)
    if not client or client.owner_id != owner.id:
        raise HTTPException(404, "Клиент не найден")
    service = Service(client_id=client.id, **payload.model_dump())
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


@router.get("/clients/{client_id}/planned", response_model=List[PlannedVisitOut])
def client_planned(
    client_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> List[PlannedVisit]:
    client = db.get(Client, client_id)
    if not client or client.owner_id != owner.id:
        raise HTTPException(404, "Клиент не найден")
    return (
        db.query(PlannedVisit)
        .filter_by(client_id=client.id)
        .order_by(PlannedVisit.planned_for)
        .all()
    )


@router.get("/reminders/due", response_model=List[ReminderWithClient])
def reminders_due(
    horizon_days: int = Query(0, ge=0, le=90, description="Насколько вперёд смотреть (0 — только созревшие)"),
    db: Session = Depends(get_db),
    owner: User = Depends(current_owner),
) -> List[ReminderWithClient]:
    """Созревшие и ближайшие напоминания мастера — для главного экрана TMA."""
    rows = due_reminders(db, owner_id=owner.id, horizon_days=horizon_days)
    today = date.today()
    out: List[ReminderWithClient] = []
    for reminder, client, service_type in rows:
        out.append(
            ReminderWithClient(
                id=reminder.id,
                client_id=client.id,
                due_at=reminder.due_at,
                status=reminder.status,
                message_text=reminder.message_text,
                sent_at=reminder.sent_at,
                client_name=client.name,
                service_type=service_type,
                days_overdue=(today - reminder.due_at).days,
            )
        )
    return out
