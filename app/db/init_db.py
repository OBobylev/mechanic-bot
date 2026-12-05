"""Инициализация схемы БД при старте.

Для MVP таблицы создаются через metadata.create_all (идемпотентно).
Когда схема начнёт меняться на живом проде — перейдём на Alembic
(роудмап, этап 7+).
"""
from app.db import models  # noqa: F401  — регистрирует таблицы в metadata
from app.db.session import Base, engine


def main() -> None:
    Base.metadata.create_all(engine)
    print("DB schema ready")


if __name__ == "__main__":
    main()
