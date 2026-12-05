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
)


def count_clients(db: Session, master: User) -> int:
    return db.query(Client).filter_by(owner_id=master.id).count()


def delete_clients(db: Session, master: User, only_demo: bool = False) -> dict:
    """Удаляет клиентов мастера вместе с их визитами, авто и планами.

    Услуги (шаблоны) и напоминания-правила мастера сохраняются.
    only_demo=True — только помеченных is_demo. Возвращает счётчики удалённого.
    """
    q = db.query(Client).filter_by(owner_id=master.id)
    if only_demo:
        q = q.filter(Client.is_demo.is_(True))
    clients = q.all()
    ids = [c.id for c in clients]
    stats = {"clients": len(ids), "services": 0, "planned": 0,
             "vehicles": 0, "messages": 0, "rules_kept": 0}
    if not ids:
        return stats

    # Визиты и планы привязаны к клиенту — удаляем; правила и шаблоны услуг оставляем.
    stats["services"] = db.query(Service).filter(Service.client_id.in_(ids)).delete(synchronize_session=False)
    stats["planned"] = db.query(PlannedVisit).filter(PlannedVisit.client_id.in_(ids)).delete(synchronize_session=False)
    stats["vehicles"] = db.query(Vehicle).filter(Vehicle.client_id.in_(ids)).delete(synchronize_session=False)
    stats["messages"] = db.query(MessageLog).filter(MessageLog.client_id.in_(ids)).delete(synchronize_session=False)
    stats["rules_kept"] = db.query(Rule).filter(Rule.client_id.in_(ids)).count()
    db.query(Client).filter(Client.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return stats
