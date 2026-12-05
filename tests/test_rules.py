"""Тесты движка правил — самое важное место продукта."""
from datetime import date

from app.db.models import Rule, RuleMode, Service, ServiceType
from app.services.rules import next_due_date


def test_oil_by_months():
    rule = Rule(service_type=ServiceType.oil, mode=RuleMode.interval_months, interval_months=10)
    last = Service(service_type=ServiceType.oil, done_at=date(2026, 2, 10), mileage=44000)
    assert next_due_date(rule, last, date(2026, 12, 5)) == date(2026, 12, 10)


def test_both_takes_earlier():
    rule = Rule(service_type=ServiceType.oil, mode=RuleMode.both,
                interval_months=10, interval_km=10000)
    last = Service(service_type=ServiceType.oil, done_at=date(2026, 1, 1), mileage=50000)
    due = next_due_date(rule, last, date(2026, 12, 5))
    # 10 000 км при 15 000 км/год ≈ 243 дня — раньше, чем 10 месяцев
    assert due is not None and due < date(2026, 11, 1)


def test_seasonal_next_march():
    rule = Rule(service_type=ServiceType.detailing, mode=RuleMode.seasonal)
    last = Service(service_type=ServiceType.detailing, done_at=date(2026, 9, 5))
    assert next_due_date(rule, last, date(2026, 12, 5)) == date(2027, 3, 1)


def test_manual_never_due():
    rule = Rule(service_type=ServiceType.wash, mode=RuleMode.manual)
    last = Service(service_type=ServiceType.wash, done_at=date(2026, 1, 1))
    assert next_due_date(rule, last, date(2026, 12, 5)) is None


def test_no_service_no_due():
    rule = Rule(service_type=ServiceType.oil, mode=RuleMode.interval_months, interval_months=10)
    assert next_due_date(rule, None, date(2026, 12, 5)) is None
