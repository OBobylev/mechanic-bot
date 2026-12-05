"""Лёгкие миграции при старте.

Postgres: колонки-перечисления создавались как нативные ENUM-типы. При расширении
списка услуг это ломается ('invalid input value for enum'). Конвертируем их в
обычный VARCHAR (idempotent). SQLite менять не нужно — там enum и так строки.
"""
from sqlalchemy import text

from app.db.session import engine

# (таблица, колонка, длина)
_TEXT_COLUMNS = [
    ("service_templates", "service_type", 32),
    ("service_templates", "mode", 16),
    ("services", "service_type", 32),
    ("rules", "service_type", 32),
    ("rules", "mode", 16),
    ("planned_visits", "service_type", 32),
    ("reminders", "status", 16),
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


def run() -> None:
    if engine.dialect.name != "postgresql":
        return

    with engine.begin() as conn:
        existing = _pg_enum_columns(conn)
        for table, column, length in _TEXT_COLUMNS:
            if (table, column) not in existing:
                continue
            # USING col::text сохраняет значения enum как строки
            conn.execute(
                text(
                    f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE VARCHAR({length}) '
                    f'USING "{column}"::text'
                )
            )
            print(f"enum->varchar: {table}.{column}")


if __name__ == "__main__":
    run()
