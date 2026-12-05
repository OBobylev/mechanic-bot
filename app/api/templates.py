"""API сценариев услуг мастера (шаблоны правил повторения)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.db.models import RuleMode, ServiceTemplate, ServiceType, User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["templates"])


def build_defaults() -> List[tuple]:
    """Базовый каталог: (категория, название, иконка, режим, км, мес).

    Интервалы — общепринятые регламенты. Мастер может менять их и удалять лишние.
    """
    return [
        # ---------- Автосервис ----------
        ("oil",            "Замена масла и фильтра",       "🛢️", RuleMode.both, 10000, 12),
        ("oil",            "Замена масла (синтетика)",     "🛢️", RuleMode.both, 15000, 12),
        ("filters",        "Воздушный фильтр",             "💨", RuleMode.both, 15000, 12),
        ("filters",        "Топливный фильтр",             "⛽", RuleMode.interval_km, 30000, None),
        ("brakes",         "Тормозные колодки (перед)",    "🛞", RuleMode.interval_km, 40000, None),
        ("brakes",         "Тормозные колодки (зад)",      "🛞", RuleMode.interval_km, 60000, None),
        ("brakes",         "Тормозные диски",              "🛞", RuleMode.interval_km, 80000, None),
        ("tires",          "Шиномонтаж: лето / зима",      "🆚", RuleMode.seasonal, None, None),
        ("tires",          "Балансировка колёс",           "⚖️", RuleMode.interval_km, 15000, None),
        ("fluids",         "Антифриз / охлаждающая",       "🧪", RuleMode.interval_months, None, 36),
        ("fluids",         "Тормозная жидкость",           "🧪", RuleMode.both, 30000, 24),
        ("fluids",         "Жидкость ГУР",                 "💧", RuleMode.interval_km, 60000, None),
        ("spark_plugs",    "Свечи зажигания",              "⚡", RuleMode.interval_km, 30000, None),
        ("timing",         "Ремень ГРМ",                   "⏱️", RuleMode.interval_km, 90000, None),
        ("battery",        "Аккумулятор (проверка)",       "🔋", RuleMode.interval_months, None, 12),
        ("suspension",     "Амортизаторы",                 "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Развал-схождение",             "📐", RuleMode.interval_km, 20000, 12),
        ("diagnostics",    "Компьютерная диагностика",     "💻", RuleMode.interval_months, None, 12),
        ("inspection",     "Плановое ТО",                  "📋", RuleMode.both, 15000, 12),
        ("climate",        "Заправка кондиционера",        "❄️", RuleMode.interval_months, None, 24),
        ("transmission",   "Масло АКПП",                   "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Масло МКПП",                   "⚙️", RuleMode.interval_km, 80000, None),
        # ---------- Детейлинг ----------
        ("detailing",      "Комплексный детейлинг",        "✨", RuleMode.seasonal, None, None),
        ("polish",         "Полировка кузова",             "🪞", RuleMode.interval_months, None, 12),
        ("ceramic",        "Керамическое покрытие",        "💎", RuleMode.interval_months, None, 24),
        ("ceramic",        "Гидрофоб / жидкое стекло",     "💧", RuleMode.interval_months, None, 12),
        ("wash",           "Мойка днища",                  "🧽", RuleMode.seasonal, None, None),
        ("wash",           "Экспресс-мойка",               "🚿", RuleMode.interval_months, None, 1),
        ("interior",       "Химчистка салона",             "🧴", RuleMode.interval_months, None, 12),
        ("interior",       "Химчистка кожаного салона",    "🪑", RuleMode.interval_months, None, 6),
        ("headlights",     "Полировка фар",                "🔦", RuleMode.interval_months, None, 12),
        ("headlights",     "Бронирование фар",             "🛡️", RuleMode.interval_months, None, 36),
        ("anti_corrosion", "Антикор днища",                "🛡️", RuleMode.interval_months, None, 18),
        ("anti_corrosion", "Обработка арок",               "🧱", RuleMode.interval_months, None, 18),
        ("detailing",      "Озонирование салона",          "🌿", RuleMode.interval_months, None, 12),
    ]


DEFAULTS = build_defaults()


class TemplateOut(BaseModel):
    id: int
    service_type: ServiceType
    title: str
    emoji: str
    mode: RuleMode
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None
    is_active: bool

    class Config:
        from_attributes = True


class TemplateUpdate(BaseModel):
    title: Optional[str] = None
    emoji: Optional[str] = None
    mode: Optional[RuleMode] = None
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None
    is_active: Optional[bool] = None


class TemplateCreate(BaseModel):
    service_type: ServiceType
    title: str
    emoji: str = "🔧"
    mode: RuleMode = RuleMode.both
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None


def ensure_default_templates(db: Session, master: User) -> List[ServiceTemplate]:
    """Досоздаёт недостающие сценарии из каталога (без дублей по названию)."""
    existing = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()
    if not existing:
        for i, (stype, title, emoji, mode, km, months) in enumerate(DEFAULTS):
            db.add(
                ServiceTemplate(
                    owner_id=master.id,
                    service_type=ServiceType(stype),
                    title=title,
                    emoji=emoji,
                    mode=mode,
                    interval_km=km,
                    interval_months=months,
                    sort_order=i,
                )
            )
        db.commit()
        return db.query(ServiceTemplate).filter_by(owner_id=master.id).order_by(ServiceTemplate.sort_order).all()

    # У мастера уже есть свои сценарии — доводим каталог до полного, не трогая существующие.
    have = {t.title.lower() for t in existing}
    next_order = max((t.sort_order for t in existing), default=0) + 1
    added = False
    for stype, title, emoji, mode, km, months in DEFAULTS:
        if title.lower() in have:
            continue
        db.add(
            ServiceTemplate(
                owner_id=master.id,
                service_type=ServiceType(stype),
                title=title,
                emoji=emoji,
                mode=mode,
                interval_km=km,
                interval_months=months,
                sort_order=next_order,
            )
        )
        next_order += 1
        added = True
    if added:
        db.commit()
    return db.query(ServiceTemplate).filter_by(owner_id=master.id).order_by(ServiceTemplate.sort_order).all()


@router.get("/templates", response_model=List[TemplateOut])
def list_templates(
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> List[ServiceTemplate]:
    return ensure_default_templates(db, master)


@router.patch("/templates/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: int,
    payload: TemplateUpdate,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> ServiceTemplate:
    tpl = db.get(ServiceTemplate, template_id)
    if not tpl or tpl.owner_id != master.id:
        raise HTTPException(404, "Сценарий не найден")
    for key, value in payload.dict(exclude_unset=True).items():
        setattr(tpl, key, value)
    db.commit()
    db.refresh(tpl)
    return tpl


@router.post("/templates", response_model=TemplateOut, status_code=201)
def create_template(
    payload: TemplateCreate,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> ServiceTemplate:
    ensure_default_templates(db, master)
    max_order = db.query(ServiceTemplate).filter_by(owner_id=master.id).count()
    tpl = ServiceTemplate(owner_id=master.id, sort_order=max_order, **payload.dict())
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return tpl


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(
    template_id: int,
    db: Session = Depends(get_db),
    master: User = Depends(current_master),
) -> None:
    tpl = db.get(ServiceTemplate, template_id)
    if not tpl or tpl.owner_id != master.id:
        raise HTTPException(404, "Сценарий не найден")
    db.delete(tpl)
    db.commit()
