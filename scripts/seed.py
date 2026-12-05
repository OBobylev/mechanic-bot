"""Демо-данные клиентов (персонажи из макета) для конкретного мастера.

Использование:
    python -m scripts.seed --tg-id 123456789
    # или через API: POST /api/admin/seed  (заголовок X-Seed-Secret)
"""
import argparse
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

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
from app.db.session import Base, SessionLocal, engine

DEMO_CLIENTS = [
    dict(name="Беслан Джамакоев", phone="+7 926 111-22-33", tg="@beslan_dz",
         car=("Toyota", "Camry", 2021, 84200),
         planned=[(date(2026, 12, 3), "слот 10:00–11:30", True)],
         services=[(ServiceType.oil, date(2026, 11, 28), 84200, 3500),
                   (ServiceType.wash, date(2026, 8, 12), 79000, 1500)],
         rule=(ServiceType.oil, RuleMode.both, 10000, 10)),
    dict(name="Мадина Омарова", phone="+7 916 555-44-22", tg="@madina_oma",
         car=("Kia", "Sportage", 2019, 61500),
         planned=[(date(2026, 12, 5), "слот 14:00–18:00", False),
                  (date(2027, 3, 1), "сезонная запись", False)],
         services=[(ServiceType.detailing, date(2026, 9, 5), 60000, 12000)],
         rule=(ServiceType.detailing, RuleMode.seasonal, None, None)),
    dict(name="Зураб Джигурдашвили", phone="+7 903 222-11-99", tg="@zurab_dzhi",
         car=("BMW", "X5", 2018, 120400),
         planned=[(date(2026, 12, 7), "слот 09:00–13:00", False)],
         services=[(ServiceType.anti_corrosion, date(2025, 6, 20), 118000, 9000)],
         rule=(ServiceType.anti_corrosion, RuleMode.interval_months, None, 18)),
    dict(name="Тимур Фазлыев", phone="+7 925 777-33-11", tg="@timur_faz",
         car=("VW", "Polo", 2020, 52100),
         planned=[(date(2026, 12, 8), "слот 16:00–17:00", False)],
         services=[(ServiceType.oil, date(2026, 2, 10), 44000, 3200)],
         rule=(ServiceType.oil, RuleMode.both, 10000, 10)),
    dict(name="Алина Каракетова", phone="+7 999 888-77-66", tg="@alina_kar",
         car=("Tesla", "Model 3", 2022, 30700),
         planned=[(date(2026, 12, 14), "слот 11:00–15:00", False)],
         services=[(ServiceType.detailing, date(2026, 9, 2), 28400, 14000)],
         rule=(ServiceType.detailing, RuleMode.seasonal, None, None)),
    dict(name="Руслан Гуцаев", phone="+7 905 123-45-67", tg="@ruslan_guts",
         car=("Lada", "Vesta", 2023, 18300),
         planned=[(date(2026, 12, 10), "слот 12:00–12:40", False)],
         services=[(ServiceType.wash, date(2026, 10, 14), 17000, 1200)],
         rule=(ServiceType.wash, RuleMode.interval_months, None, 3)),
    dict(name="Гаджи Махмудов", phone="+7 911 987-65-43", tg=None,
         car=("Ford", "Focus", 2017, 145000),
         planned=[],
         services=[(ServiceType.oil, date(2026, 7, 1), 138000, 3000)],
         rule=(ServiceType.oil, RuleMode.interval_km, 10000, None)),
]


def seed_for_master(db: Session, master: User) -> int:
    """Заливает демо-клиентов мастеру. Идемпотентно по имени клиента.

    Если клиент с таким именем уже есть (например, залит до появления флага),
    помечаем его как демо, чтобы /cleardemo мог его найти.
    """
    created = 0
    demo_names = {item["name"] for item in DEMO_CLIENTS}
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

        for stype, done_at, km, price in item["services"]:
            db.add(Service(client_id=client.id, vehicle_id=vehicle.id, service_type=stype,
                           done_at=done_at, mileage=km, price=price))

        stype, mode, km_rule, months_rule = item["rule"]
        db.add(Rule(client_id=client.id, vehicle_id=vehicle.id, service_type=stype,
                    mode=mode, interval_km=km_rule, interval_months=months_rule))

        for planned_for, slot_note, confirmed in item["planned"]:
            db.add(PlannedVisit(client_id=client.id, service_type=stype,
                                planned_for=planned_for, slot_note=slot_note,
                                confirmed=confirmed))
        created += 1

    db.commit()
    return created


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
    parser.add_argument("--tg-id", type=int, default=None, help="tg_user_id мастера (по умолчанию — первый)")
    args = parser.parse_args()
    run(args.tg_id)
