"""Лёгкие миграции при старте (Postgres и SQLite).

1) Postgres: колонки-перечисления создавались как нативные ENUM-типы. При расширении
   списка услуг это ломается ('invalid input value for enum'). Конвертируем в VARCHAR.
2) Добавляем новые колонки, которые create_all не создаёт в существующих таблицах.

Все операции идемпотентны.
"""
from sqlalchemy import inspect, text

from app.db.session import engine

# (таблица, колонка, длина) — enum-колонки для конвертации в Postgres
_ENUM_TEXT_COLUMNS = [
    ("service_templates", "service_type", 32),
    ("service_templates", "mode", 16),
    ("services", "service_type", 32),
    ("rules", "service_type", 32),
    ("rules", "mode", 16),
    ("planned_visits", "service_type", 32),
    ("reminders", "status", 16),
]

# (таблица, колонка, DDL-тип) — новые колонки, добавляемые в имеющиеся таблицы
_NEW_COLUMNS = [
    ("clients", "is_demo", "BOOLEAN DEFAULT FALSE"),
    ("planned_visits", "notes", "TEXT"),
    ("services", "visit_group", "VARCHAR(36)"),
    ("planned_visits", "price", "INTEGER"),
    ("service_templates", "price", "INTEGER"),
    ("services", "title", "VARCHAR(64)"),
    ("planned_visits", "title", "VARCHAR(64)"),
    ("planned_visits", "visit_group", "VARCHAR(36)"),
]


def _pg_enum_columns(conn) -> set:
    rows = conn.execute(
        text(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND data_type = 'USER-DEFINED'
            """
        )
    ).fetchall()
    return {(r[0], r[1]) for r in rows}


def _existing_columns() -> set:
    insp = inspect(engine)
    out = set()
    for table in insp.get_table_names():
        for col in insp.get_columns(table):
            out.add((table, col["name"]))
    return out


def run() -> None:
    # 1) Postgres: enum -> varchar
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            enum_cols = _pg_enum_columns(conn)
            for table, column, length in _ENUM_TEXT_COLUMNS:
                if (table, column) not in enum_cols:
                    continue
                conn.execute(
                    text(
                        f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE VARCHAR({length}) '
                        f'USING "{column}"::text'
                    )
                )
                print(f"enum->varchar: {table}.{column}")

    # 2) Новые колонки (обе СУБД)
    existing = _existing_columns()
    with engine.begin() as conn:
        for table, column, ddl_type in _NEW_COLUMNS:
            if (table, column) in existing:
                continue
            conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl_type}'))
            print(f"add column: {table}.{column}")

    # 3) Postgres: rules.client_id должен быть NULLable (правила переживают удаление клиента)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            try:
                conn.execute(text('ALTER TABLE "rules" ALTER COLUMN "client_id" DROP NOT NULL'))
                print("rules.client_id -> nullable")
            except Exception as exc:  # noqa: BLE001
                print(f"skip rules.client_id: {exc}")


if __name__ == "__main__":
    run()
