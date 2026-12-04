"""Наполняет БД демо-данными (персонажи из макета). Идемпотентен по tg_user_id мастера."""
from datetime import date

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

MASTER_TG_ID = 100000001


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.query(User).filter_by(tg_user_id=MASTER_TG_ID).first():
            print("Сид уже залит — пропускаю.")
            return

        master = User(tg_user_id=MASTER_TG_ID, name="Хабиб Охрана", tg_username="khabib_ohrana")
        db.add(master)
        db.flush()

        data = [
            dict(name="Беслан Джамакоев", phone="+7 926 111-22-33", tg="@beslan_dz",
                 car=("Toyota", "Camry", 2021, 84200),
                 planned=[(date(2026, 12, 3), "слот 10:00–11:30", True)],
                 services=[(ServiceType.oil, date(2026, 11, 28), 84200, 3500),
                           (ServiceType.wash, date(2026, 8, 12), 79000, 1500)],
                 rule=(ServiceType.oil, RuleMode.both, 10000, 10)),
            dict(name="Мадина Омарова", phone="+7 916 555-44-22", tg="@madina_oma",
                 car=("Kia", "Sportage", 2019, 61500),
                 planned=[(date(2026, 12, 5), "слот 14:00–18:00", False)],
                 services=[(ServiceType.detailing, date(2026, 9, 5), 60000, 12000)],
                 rule=(ServiceType.detailing, RuleMode.seasonal, None, None)),
            dict(name="Зураб Джигурдашвили", phone="+7 903 222-11-99", tg="@zurab_dzhi",
                 car=("BMW", "X5", 2018, 120400),
                 planned=[(date(2026, 12, 7), "слот 09:00–13:00", False)],
                 services=[(ServiceType.anti_corrosion, date(2026, 11, 25), 118000, 9000)],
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

        for item in data:
            client = Client(owner_id=master.id, name=item["name"], phone=item["phone"],
                            tg_username=item["tg"])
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

        db.commit()
        print(f"Готово: мастер {master.name}, клиентов: {len(data)}")


if __name__ == "__main__":
    seed()
