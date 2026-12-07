"""Календарь визитов и напоминаний мастера."""
from datetime import date, timedelta
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.db.models import Client, PlannedVisit, Service, User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["calendar"])


def _range(anchor: date, view: str) -> tuple[date, date]:
    """Начало и конец периода (включительно)."""
    if view == "week":
        start = anchor - timedelta(days=anchor.weekday())  # понедельник
        return start, start + timedelta(days=6)
    # month
    start = anchor.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start, nxt - timedelta(days=1)


@router.get("/calendar")
def calendar(
    view: str = Query("week", pattern="^(week|month)$"),
    anchor: str = Query(None, description="YYYY-MM-DD, по умолчанию — сегодня"),
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> dict:
    """События за неделю/месяц: прошлые визиты (факт) и будущие напоминания/планы."""
    try:
        base = date.fromisoformat(anchor) if anchor else date.today()
    except ValueError:
        base = date.today()
    start, end = _range(base, view)
    today = date.today()

    names = {
        c.id: c.name
        for c in db.query(Client).filter_by(owner_id=master.id).all()
    }

    events: List[dict] = []

    # Факты — только состоявшиеся визиты (дата не в будущем).
    # Даже если по ошибке в services попала будущая дата, в календаре не покажем её как «был».
    for s in (
        db.query(Service)
        .filter(Service.client_id.in_(names.keys()) if names else False)
        .filter(Service.done_at >= start, Service.done_at <= end, Service.done_at <= today)
        .all()
    ):
        events.append({
            "type": "past",
            "date": s.done_at.isoformat(),
            "client_id": s.client_id,
            "client_name": names.get(s.client_id, "—"),
            "service_type": s.service_type.value,
            "title": s.title,
            "price": s.price,
            "id": s.id,
        })

    # Планы — запланированные визиты
    for p in (
        db.query(PlannedVisit)
        .filter(PlannedVisit.client_id.in_(names.keys()) if names else False)
        .filter(PlannedVisit.planned_for >= start, PlannedVisit.planned_for <= end)
        .all()
    ):
        events.append({
            "type": "planned",
            "date": p.planned_for.isoformat(),
            "client_id": p.client_id,
            "client_name": names.get(p.client_id, "—"),
            "service_type": p.service_type.value,
            "title": p.title,
            "confirmed": p.confirmed,
            "slot_note": p.slot_note,
            "id": p.id,
        })

    # Напоминания — «созревшие» по правилам, включая просроченные
    from app.services.rules import due_reminders

    for rem, client, stype in due_reminders(db, owner_id=master.id, horizon_days=max(0, (end - today).days)):
        if rem.due_at < start or rem.due_at > end:
            continue
        events.append({
            "type": "reminder",
            "date": rem.due_at.isoformat(),
            "client_id": client.id,
            "client_name": client.name,
            "service_type": stype.value if stype else None,
            "id": None,
        })

    events.sort(key=lambda e: (e["date"], e["type"]))
    return {
        "view": view,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "today": today.isoformat(),
        "events": events,
    }
