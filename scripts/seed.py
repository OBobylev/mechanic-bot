"""Демо-данные для беты: 5 клиентов с историей, планами и напоминаниями.

Использование:
    python -m scripts.seed --tg-id 123456789
    # или через API: POST /api/admin/seed

Все клиенты помечаются is_demo=True (удаляются командой /cleardemo).
"""
import argparse
import uuid
from datetime import date, timedelta
from typing import Optional

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session

from app.db.models import (
    Client,
    RuleMode,
    PlannedVisit,
    Rule,
    Service,
    ServiceType,
    User,
    Vehicle,
    VisitPart,
)
from app.db.session import Base, SessionLocal, engine

TODAY = date.today()


def _months_ago(months: int, days: int = 0) -> date:
    return TODAY - relativedelta(months=months) + timedelta(days=days)


def _days_from_now(d: int) -> date:
    return TODAY + timedelta(days=d)


def _visit(client_id: int, vehicle_id: Optional[int], done_at: date,
           items: list, mileage: Optional[int], notes: Optional[str],
           parts: list = None) -> list:
    """Один визит = несколько услуг + запчасти с общим visit_group."""
    group = str(uuid.uuid4())
    rows = []
    for stype, title, price in items:
        rows.append(Service(
            client_id=client_id, vehicle_id=vehicle_id, visit_group=group,
            service_type=stype, title=title, done_at=done_at,
            mileage=mileage, price=price, notes=notes,
        ))
    for pname, pprice in (parts or []):
        rows.append(VisitPart(client_id=client_id, visit_group=group,
                              name=pname, price=pprice))
    return rows


def seed_for_master(db: Session, master: User) -> int:
    """Заливает 5 демо-клиентов. Идемпотентно по имени клиента."""
    created = 0
    demo_names = {c["name"] for c in DEMO_CLIENTS}

    for item in DEMO_CLIENTS:
        existing = db.query(Client).filter_by(owner_id=master.id, name=item["name"]).first()
        if existing:
            if not existing.is_demo:
                existing.is_demo = True
            continue

        client = Client(owner_id=master.id, name=item["name"], phone=item["phone"],
                        tg_username=item["tg"], is_demo=True)
        db.add(client)
        db.flush()

        make, model, year, mileage = item["car"]
        vehicle = Vehicle(client_id=client.id, make=make, model=model, year=year,
                          current_mileage=mileage)
        db.add(vehicle)
        db.flush()

        # --- история визитов (1..3 визита, каждый на 1..N услуг) ---
        for v in item["visits"]:
            db.add_all(_visit(client.id, vehicle.id, v["date"], v["items"],
                              v.get("mileage", mileage), v.get("notes"),
                              v.get("parts")))

        # --- правила (по услугам, которые есть в истории) ---
        rules_map = {}
        for v in item["visits"]:
            for stype, title, price in v["items"]:
                rules_map.setdefault(stype, (title, price))
        for stype, (title, price) in rules_map.items():
            mode, km, months = RULE_FOR[stype]
            db.add(Rule(client_id=client.id, vehicle_id=vehicle.id, service_type=stype,
                        mode=mode, interval_km=km, interval_months=months))

        # --- плановые визиты (1..N услуг в одном визите) ---
        for p in item["planned"]:
            group = str(uuid.uuid4())
            for stype, title, price in p["items"]:
                db.add(PlannedVisit(
                    client_id=client.id, visit_group=group, service_type=stype,
                    title=title, planned_for=p["date"], slot_note=p.get("slot"),
                    price=price, confirmed=p.get("confirmed", False),
                ))
            for pname, pprice in p.get("parts", []):
                db.add(VisitPart(client_id=client.id, visit_group=group,
                                 name=pname, price=pprice))

        created += 1

    db.commit()
    return created


# --- интервалы правил по типам (как в каталоге; локально, чтобы не было циклического импорта) ---
RULE_FOR = {
    ServiceType.oil: (RuleMode.both, 10000, 12),
    ServiceType.filters: (RuleMode.interval_km, 15000, None),
    ServiceType.brakes: (RuleMode.interval_km, 40000, None),
    ServiceType.tires: (RuleMode.seasonal, None, None),
    ServiceType.fluids: (RuleMode.both, 30000, 24),
    ServiceType.spark_plugs: (RuleMode.interval_km, 40000, None),
    ServiceType.timing: (RuleMode.interval_km, 100000, None),
    ServiceType.battery: (RuleMode.interval_months, None, 12),
    ServiceType.suspension: (RuleMode.interval_km, 90000, None),
    ServiceType.steering: (RuleMode.interval_km, 80000, None),
    ServiceType.diagnostics: (RuleMode.interval_months, None, 12),
    ServiceType.inspection: (RuleMode.both, 15000, 12),
    ServiceType.climate: (RuleMode.interval_months, None, 24),
    ServiceType.transmission: (RuleMode.interval_km, 60000, None),
    ServiceType.alignment: (RuleMode.both, 20000, 12),
    ServiceType.engine: (RuleMode.interval_months, None, 12),
    ServiceType.polish: (RuleMode.interval_months, None, 12),
    ServiceType.ceramic: (RuleMode.interval_months, None, 24),
    ServiceType.interior: (RuleMode.interval_months, None, 12),
    ServiceType.wash: (RuleMode.interval_months, None, 1),
    ServiceType.detailing: (RuleMode.seasonal, None, None),
    ServiceType.anti_corrosion: (RuleMode.interval_months, None, 18),
    ServiceType.headlights: (RuleMode.interval_months, None, 12),
}

# --- данные ---
# Напоминания: последний визит по типу выбран так, чтобы next_due попал в ближайший месяц.
DEMO_CLIENTS = [
    dict(
        name="Александр Волков", phone="+7 916 240-18-73", tg="@a_volkov",
        car=("BMW", "3 серии (F30)", 2018, 96_400),
        visits=[
            # напоминание: диагностика ДВС через ~10 дней (правило 12 мес)
            dict(date=_months_ago(12, 10), mileage=88_000, notes="Плановое ТО",
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500),
                        (ServiceType.filters, "Замена салонного фильтра", 1800),
                        (ServiceType.engine, "Компьютерная диагностика ДВС", 3000)],
                 parts=[("Масло Castrol Edge 5W-30, 6 л", 6500),
                        ("Фильтр масляный MANN", 1200),
                        ("Фильтр салонный угольный", 2500)]),
            dict(date=_months_ago(2, 0), mileage=93_500, notes="Скрип передних колодок",
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500),
                        (ServiceType.brakes, "Замена передних тормозных колодок", 5500),
                        (ServiceType.brakes, "Диагностика тормозной системы", 2000)],
                 parts=[("Колодки передние Textar", 7800),
                        ("Датчик износа колодок", 900)]),
        ],
        planned=[
            dict(date=_days_from_now(6), slot="10:00", confirmed=True,
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500),
                        (ServiceType.filters, "Замена воздушного фильтра", 1500)],
                 parts=[("Масло Castrol Edge 5W-30, 6 л", 6500),
                        ("Фильтр воздушный MANN", 2400)]),
        ],
    ),
    dict(
        name="Дмитрий Соколов", phone="+7 903 771-05-22", tg="@d_sokolov",
        car=("BMW", "X5 (G05)", 2021, 61_800),
        visits=[
            # напоминание: кондиционер через ~20 дней (24 мес)
            dict(date=_months_ago(24, 20), mileage=30_000, notes="Заправка перед летом",
                 items=[(ServiceType.climate, "Заправка кондиционера", 4500)]),
            dict(date=_months_ago(2, 0), mileage=59_900, notes=None,
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500)],
                 parts=[("Масло BMW TwinPower 5W-30, 7 л", 9200),
                        ("Фильтр масляный BMW", 1600)]),
        ],
        planned=[
            dict(date=_days_from_now(20), slot="14:00", confirmed=False,
                 items=[(ServiceType.inspection, "Плановое ТО", 3500)]),
        ],
    ),
    dict(
        name="Мария Кузнецова", phone="+7 925 118-64-09", tg="@m_kuznetsova",
        car=("BMW", "X1 (F48)", 2020, 47_600),
        visits=[
            # напоминание: АКБ через ~5 дней (12 мес)
            dict(date=_months_ago(12, 5), mileage=41_000, notes="Проверка АКБ",
                 items=[(ServiceType.battery, "Проверка / замена АКБ", 1500)]),
            dict(date=_months_ago(6, 0), mileage=44_200, notes=None,
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500)],
                 parts=[("Масло Castrol 5W-30, 4 л", 5200),
                        ("Фильтр масляный MANN", 1100)]),
            dict(date=_months_ago(3, 0), mileage=46_500, notes="Шиномонтаж на зиму",
                 items=[(ServiceType.tires, "Шиномонтаж (комплект)", 6000)]),
        ],
        planned=[
            dict(date=_days_from_now(4), slot="16:30", confirmed=False,
                 items=[(ServiceType.brakes, "Замена задних тормозных колодок", 5000),
                        (ServiceType.brakes, "Диагностика тормозной системы", 2000)],
                 parts=[("Колодки задние Brembo", 6900)]),
        ],
    ),
    dict(
        name="Сергей Лебедев", phone="+7 909 335-77-14", tg="@s_lebedev",
        car=("BMW", "5 серии (G30)", 2019, 112_300),
        visits=[
            # напоминание: тормозная жидкость просрочена на ~8 дней (24 мес)
            dict(date=_months_ago(24, -8), mileage=90_000, notes="Замена ТЖ",
                 items=[(ServiceType.fluids, "Замена тормозной жидкости", 3500)]),
            dict(date=_months_ago(7, 0), mileage=109_000, notes="ТО",
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500),
                        (ServiceType.filters, "Замена воздушного фильтра", 1500),
                        (ServiceType.filters, "Замена салонного фильтра", 1800)],
                 parts=[("Масло Mobil 1 ESP 5W-30, 6.5 л", 8400),
                        ("Фильтр масляный MANN", 1400),
                        ("Фильтр воздушный MANN", 2300),
                        ("Фильтр салонный угольный", 2700)]),
        ],
        planned=[
            dict(date=_days_from_now(12), slot="09:30", confirmed=True,
                 items=[(ServiceType.alignment, "Развал-схождение", 5000)]),
        ],
    ),
    dict(
        name="Анна Морозова", phone="+7 977 402-51-88", tg="@a_morozova",
        car=("BMW", "X3 (F25)", 2017, 141_900),
        visits=[
            # напоминание: диагностика ДВС через ~25 дней (12 мес)
            dict(date=_months_ago(12, 25), mileage=132_000, notes="Диагностика",
                 items=[(ServiceType.engine, "Компьютерная диагностика ДВС", 3000)]),
            dict(date=_months_ago(4, 0), mileage=139_400, notes=None,
                 items=[(ServiceType.oil, "Замена масла и масляного фильтра", 4500),
                        (ServiceType.filters, "Замена топливного фильтра", 4500)],
                 parts=[("Масло Liqui Moly 5W-30, 5 л", 6400),
                        ("Фильтр топливный MANN", 4900)]),
        ],
        planned=[],
    ),
]


def run(tg_id: Optional[int] = None) -> int:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if tg_id is None:
            master = db.query(User).order_by(User.id).first()
            if master is None:
                print("Нет мастеров в БД. Сначала откройте бота и нажмите /start.")
                return 0
        else:
            master = db.query(User).filter_by(tg_user_id=tg_id).first()
            if master is None:
                print(f"Мастер tg_id={tg_id} не найден. Откройте бота и нажмите /start.")
                return 0
        n = seed_for_master(db, master)
        print(f"Добавлено клиентов: {n} (мастер: {master.name}, tg_id={master.tg_user_id})")
        return n


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Залить демо-клиентов мастеру")
    parser.add_argument("--tg-id", type=int, default=None)
    args = parser.parse_args()
    run(args.tg_id)
