"""Движок правил: вычисляет, когда клиент «созрел» на повторный визит."""
from datetime import date
from typing import List, Optional, Tuple

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session

from app.db.models import Client, Reminder, ReminderStatus, Rule, RuleMode, Service, ServiceType


def next_due_date(rule: Rule, last_service: Optional[Service], today: date) -> Optional[date]:
    """Когда по правилу наступит следующее напоминание.

    Возвращает дату, когда напоминание станет актуальным, или None для режима manual.
    """
    if rule.mode == RuleMode.manual or last_service is None:
        return None

    base = last_service.done_at
    candidates: List[date] = []

    if rule.mode in (RuleMode.interval_months, RuleMode.both) and rule.interval_months:
        candidates.append(base + relativedelta(months=rule.interval_months))

    if rule.mode in (RuleMode.interval_km, RuleMode.both) and rule.interval_km and last_service.mileage:
        # Оценка: если пробег неизвестен на сегодня, берём реальный пробег авто.
        # Здесь упрощённо: по факту клиент вернётся, когда наездит интервал.
        # Следующий визит прогнозируем через средний пробег ~15 000 км/год.
        avg_km_per_day = 15000 / 365
        days = max(1, int(round(rule.interval_km / avg_km_per_day)))
        candidates.append(base + relativedelta(days=days))

    if rule.mode == RuleMode.seasonal:
        candidates.append(_next_season(today))

    if not candidates:
        return None
    return min(candidates) if rule.mode == RuleMode.both else candidates[0]


def _next_season(today: date) -> date:
    """Ближайшая сезонная дата: март или сентябрь."""
    candidates = [date(today.year, 3, 1), date(today.year, 9, 1)]
    for c in candidates:
        if c >= today:
            return c
    return date(today.year + 1, 3, 1)


def due_reminders(
    db: Session, owner_id: int, horizon_days: int = 0
) -> List[Tuple[Reminder, Client, Optional[ServiceType]]]:
    """Возвращает (reminder, client, service_type) для напоминаний, актуальных к дате.

    Для MVP не храним материализованные reminders каждый день — считаем на лету.
    Этап 6 будет сохранять их и рассылать дайджест.
    """
    today = date.today()
    horizon = today.toordinal() + horizon_days
    results: List[Tuple[Reminder, Client, Optional[ServiceType]]] = []

    clients = db.query(Client).filter_by(owner_id=owner_id).all()
    for client in clients:
        rules = db.query(Rule).filter_by(client_id=client.id).all()
        for rule in rules:
            last_service = (
                db.query(Service)
                .filter_by(client_id=client.id, service_type=rule.service_type)
                .order_by(Service.done_at.desc())
                .first()
            )
            due = next_due_date(rule, last_service, today)
            if due is None:
                continue
            if due.toordinal() > horizon:
                continue
            # already handled?
            existing = (
                db.query(Reminder)
                .filter_by(client_id=client.id, rule_id=rule.id)
                .filter(Reminder.status.in_([ReminderStatus.sent, ReminderStatus.done, ReminderStatus.dismissed]))
                .filter(Reminder.due_at >= due)
                .first()
            )
            if existing:
                continue
            results.append(
                (
                    Reminder(
                        id=0,
                        client_id=client.id,
                        rule_id=rule.id,
                        due_at=due,
                        status=ReminderStatus.due,
                    ),
                    client,
                    rule.service_type,
                )
            )

    results.sort(key=lambda r: r[0].due_at)
    return results
