"""Безопасный ввод секретов в .env, без echo в терминал.

Запуск:  .venv/bin/python scripts/set_secret.py
Запрашивает BOT_TOKEN (скрыто), при необходимости PUBLIC_BASE_URL и WEBHOOK_SECRET.
"""
import getpass
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"


def read_env() -> dict:
    data = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
    return data


def write_env(data: dict) -> None:
    lines = [f"{k}={v}" for k, v in data.items()]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(ENV_PATH, 0o600)


def main() -> None:
    data = read_env()

    token = getpass.getpass("BOT_TOKEN (ввод скрыт): ").strip()
    if not token:
        print("Токен не введён — ничего не меняю.")
        return
    if ":" not in token:
        print("Похоже, это не токен бота (ожидается формат 123456:ABC...). Повторите.")
        return
    data["BOT_TOKEN"] = token

    base = input(f"PUBLIC_BASE_URL [{data.get('PUBLIC_BASE_URL', 'https://example.com')}]: ").strip()
    if base:
        data["PUBLIC_BASE_URL"] = base.rstrip("/")
        data["TMA_URL"] = data["PUBLIC_BASE_URL"] + "/webapp/"

    if not data.get("WEBHOOK_SECRET") or data["WEBHOOK_SECRET"] == "change-me":
        data["WEBHOOK_SECRET"] = secrets.token_hex(32)
        print("WEBHOOK_SECRET сгенерирован случайно.")
    else:
        keep = input("WEBHOOK_SECRET уже задан — оставить? [Y/n]: ").strip().lower()
        if keep == "n":
            data["WEBHOOK_SECRET"] = secrets.token_hex(32)
            print("WEBHOOK_SECRET перегенерирован.")

    write_env(data)
    print("\nOK: .env обновлён (права 600). BOT_TOKEN не выводился на экран.")


if __name__ == "__main__":
    main()
