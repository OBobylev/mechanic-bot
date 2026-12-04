# Механик — напоминания для самозанятых

Telegram-бот + Mini App для механиков и детейлеров: база клиентов и авто-напоминания
клиентам о повторном визите (замена масла, детейлинг, антикор).

## Стек

- **Python 3.9+**, venv в `.venv`
- **FastAPI** — REST API для TMA
- **SQLAlchemy 2** — модели; SQLite на dev, Postgres на проде (через `DATABASE_URL`)
- **aiogram 3** — Telegram-бот
- **Telegram Mini App** — фронт (статика в `app/webapp`)

## Структура

```
app/
  core/config.py      настройки из .env
  db/session.py       движок и сессии
  db/models.py        модели: users, clients, vehicles, services,
                      planned_visits, rules, reminders, messages_log
  api/                эндпоинты (в работе)
  bot/                aiogram-бот (в работе)
  services/           движок напоминаний (в работе)
  webapp/             TMA-фронт
tests/                pytest
scripts/              служебные скрипты
```

## Быстрый старт (dev)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Проверка: <http://127.0.0.1:8000/health> → `{"status":"ok","env":"dev"}`
Документация API: <http://127.0.0.1:8000/docs>

## Модель данных и правила

- `ServiceType`: `oil` (масло), `detailing` (детейлинг), `anti_corrosion` (антикор), `wash` (мойка).
- `Rule.mode`:
  - `interval_km` — по пробегу;
  - `interval_months` — по времени;
  - `both` — что раньше;
  - `seasonal` — сезонно (детейлинг: март/сентябрь);
  - `manual` — только вручную.
- `Reminder` создаётся **движком** (этап 6) из правила и последнего `Service`,
  а не руками. Статусы: `due → sent → done | snoozed | dismissed`.

## Роудмап

| # | Этап | Статус |
|---|---|---|
| 0 | Репозиторий и структура | ✅ |
| 1 | Скелет FastAPI, `/health` | ✅ |
| 2 | Модели БД, миграции, сид | 🔄 || 3 | API CRM (клиенты, визиты, «созревшие») | ⏳ |
| 4 | Telegram-бот, вход в TMA, `initData` | ⏳ |
| 5 | TMA-фронт поверх API | ⏳ |
| 6 | Движок напоминаний + утренний дайджест | ⏳ |
| 7 | Деплой: вебхук, HTTPS, Postgres | ⏳ |
| 8 | Пилот 3–5 мастеров, метрики | ⏳ |
