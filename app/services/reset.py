"""Очистка данных мастера: клиенты и всё, что к ним относится."""
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    Client,
    MessageLog,
    PlannedVisit,
    Rule,
    Service,
    User,
    Vehicle,
    VisitPart,
)


def count_clients(db: Session, master: User, mode: str = "all") -> int:
    q = db.query(Client).filter_by(owner_id=master.id)
    if mode == "demo":
        q = q.filter(Client.is_demo.is_(True))
    elif mode == "custom":
        q = q.filter(Client.is_demo.is_(False))
    return q.count()


def delete_clients(db: Session, master: User, only_demo: bool = False, mode: str = None) -> dict:
    """Удаляет клиентов мастера вместе с их визитами, авто и планами.

    Услуги (шаблоны) и напоминания-правила мастера сохраняются.
    only_demo=True — только помеченных is_demo. Возвращает счётчики удалённого.
    """
    mode = mode or ("demo" if only_demo else "all")
    q = db.query(Client).filter_by(owner_id=master.id)
    if mode == "demo":
        q = q.filter(Client.is_demo.is_(True))
    elif mode == "custom":
        q = q.filter(Client.is_demo.is_(False))
    clients = q.all()
    ids = [c.id for c in clients]
    stats = {"clients": len(ids), "services": 0, "planned": 0,
             "vehicles": 0, "messages": 0, "rules_kept": 0}
    if not ids:
        return stats

    # Визиты и планы привязаны к клиенту — удаляем; правила и шаблоны услуг оставляем.
    stats["services"] = db.query(Service).filter(Service.client_id.in_(ids)).delete(synchronize_session=False)
    stats["planned"] = db.query(PlannedVisit).filter(PlannedVisit.client_id.in_(ids)).delete(synchronize_session=False)

    # Правила сохраняем, но снимаем FK-ссылки на удаляемые авто/клиентов,
    # иначе Postgres не даст удалить vehicles/clients (rules.*_fkey).
    vehicle_ids = [
        v.id for v in db.query(Vehicle.id).filter(Vehicle.client_id.in_(ids)).all()
    ]
    if vehicle_ids:
        db.query(Rule).filter(Rule.vehicle_id.in_(vehicle_ids)).update(
            {Rule.vehicle_id: None}, synchronize_session=False
        )
    db.query(Rule).filter(Rule.client_id.in_(ids)).update(
        {Rule.client_id: None}, synchronize_session=False
    )
    db.flush()

    stats["vehicles"] = db.query(Vehicle).filter(Vehicle.client_id.in_(ids)).delete(synchronize_session=False)
    stats["messages"] = db.query(MessageLog).filter(MessageLog.client_id.in_(ids)).delete(synchronize_session=False)
    db.query(VisitPart).filter(VisitPart.client_id.in_(ids)).delete(synchronize_session=False)
    stats["rules_kept"] = db.query(Rule).filter(Rule.client_id.is_(None)).count()
    db.query(Client).filter(Client.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return stats


def count_custom_services(db: Session, master: User) -> int:
    """Услуги, которых нет в базовом каталоге (добавлены вручную)."""
    from app.api.templates import DEFAULTS
    from app.db.models import ServiceTemplate

    catalog = {d[1].lower() for d in DEFAULTS}
    rows = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()
    return sum(1 for t in rows if t.title.lower() not in catalog)


def delete_custom_services(db: Session, master: User) -> int:
    """Удаляет услуги, добавленные вручную (не из каталога)."""
    from app.api.templates import DEFAULTS
    from app.db.models import ServiceTemplate

    catalog = {d[1].lower() for d in DEFAULTS}
    rows = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()
    removed = 0
    for t in rows:
        if t.title.lower() not in catalog:
            db.delete(t)
            removed += 1
    db.commit()
    return removed
