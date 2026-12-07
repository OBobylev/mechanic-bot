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


def _titles_by_type(db, owner_id):
    from app.db.models import ServiceTemplate
    out = {}
    for t in db.query(ServiceTemplate).filter_by(owner_id=owner_id).order_by(ServiceTemplate.sort_order):
        out.setdefault(t.service_type, t.title)
    return out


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

    def _group(rows, date_attr, type_):
        """Группирует строки одного визита (visit_group) в одно событие."""
        groups: dict = {}
        for r in rows:
            key = getattr(r, "visit_group", None) or f"solo-{r.id}"
            groups.setdefault(key, []).append(r)
        out = []
        for key, items in groups.items():
            items.sort(key=lambda x: x.id)
            first = items[0]
            out.append({
                "type": type_,
                "date": getattr(first, date_attr).isoformat(),
                "client_id": first.client_id,
                "client_name": names.get(first.client_id, "—"),
                "id": first.id,
                "confirmed": getattr(first, "confirmed", None),
                "slot_note": getattr(first, "slot_note", None),
                "total": sum((x.price or 0) for x in items) or None,
                "items": [
                    {
                        "service_type": x.service_type.value,
                        "title": getattr(x, "title", None),
                        "price": getattr(x, "price", None),
                    }
                    for x in items
                ],
            })
        return out

    # Факты — только состоявшиеся визиты (дата не в будущем)
    past_rows = (
        db.query(Service)
        .filter(Service.client_id.in_(names.keys()) if names else False)
        .filter(Service.done_at >= start, Service.done_at <= end, Service.done_at <= today)
        .all()
    )
    events.extend(_group(past_rows, "done_at", "past"))

    # Планы — запланированные визиты
    planned_rows = (
        db.query(PlannedVisit)
        .filter(PlannedVisit.client_id.in_(names.keys()) if names else False)
        .filter(PlannedVisit.planned_for >= start, PlannedVisit.planned_for <= end)
        .all()
    )
    events.extend(_group(planned_rows, "planned_for", "planned"))

    # Напоминания — «созревшие» по правилам, включая просроченные
    from app.services.rules import due_reminders
    tmap = _titles_by_type(db, master.id)

    for rem, client, stype in due_reminders(db, owner_id=master.id, horizon_days=max(0, (end - today).days)):
        if rem.due_at < start or rem.due_at > end:
            continue
        events.append({
            "type": "reminder",
            "date": rem.due_at.isoformat(),
            "client_id": client.id,
            "client_name": client.name,
            "service_type": stype.value if stype else None,
            "items": [{"service_type": stype.value if stype else None,
                       "title": tmap.get(stype) if stype else None, "price": None}],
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
