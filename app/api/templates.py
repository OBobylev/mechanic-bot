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

    Обобщён по публичному каталогу FIT SERVICE (fitauto.ru/booking):
    без подтипов авто (грузовик/мото и т.п.) и без цен — цены вводит сам мастер.
    Интервалы — общепринятые регламенты, мастер может менять и удалять.
    """
    return [
        # ---------- Жидкости и фильтры ----------
        ("oil",            "Замена масла и масляного фильтра", "🛢️", RuleMode.both, 10000, 12),
        ("filters",        "Замена воздушного фильтра",         "💨", RuleMode.both, 15000, 12),
        ("filters",        "Замена салонного фильтра",          "🌬️", RuleMode.interval_km, 15000, None),
        ("filters",        "Замена топливного фильтра",         "⛽", RuleMode.interval_km, 30000, None),
        ("fluids",         "Замена тормозной жидкости",         "🧪", RuleMode.both, 30000, 24),
        ("fluids",         "Замена охлаждающей жидкости",       "🧪", RuleMode.interval_months, None, 36),
        ("fluids",         "Замена жидкости ГУР",               "💧", RuleMode.interval_km, 60000, None),
        # ---------- Двигатель ----------
        ("diagnostics",    "Диагностика ДВС и электронных систем", "💻", RuleMode.interval_months, None, 12),
        ("engine",         "Прочистка дроссельной заслонки",    "🌀", RuleMode.interval_km, 40000, None),
        ("engine",         "Прочистка форсунок",                "🔧", RuleMode.interval_km, 40000, None),
        # ---------- Ходовая часть ----------
        ("suspension",     "Диагностика ходовой части",         "🔍", RuleMode.interval_km, 20000, 12),
        ("suspension",     "Замена амортизаторов передней подвески", "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена амортизаторов задней подвески",   "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена опоры стойки/амортизатора",  "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена пыльника/отбойника амортизатора", "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена пружины/рессоры подвески",   "🔧", RuleMode.interval_km, 100000, None),
        ("inspection",     "Технический осмотр транспортного средства", "📋", RuleMode.interval_months, None, 12),
        # ---------- Рулевое управление ----------
        ("steering",       "Замена рулевой тяги",               "🔩", RuleMode.interval_km, 80000, None),
        ("steering",       "Замена пыльника рулевой рейки",     "🔩", RuleMode.interval_km, 60000, None),
        # ---------- Тормозная система ----------
        ("brakes",         "Диагностика тормозной системы",     "🛑", RuleMode.interval_km, 20000, 12),
        ("brakes",         "Замена передних тормозных колодок", "🛞", RuleMode.interval_km, 40000, None),
        ("brakes",         "Замена задних тормозных колодок",   "🛞", RuleMode.interval_km, 60000, None),
        ("brakes",         "Замена задних барабанных колодок",  "🛞", RuleMode.interval_km, 80000, None),
        ("brakes",         "Замена тормозных дисков передней оси", "🛞", RuleMode.interval_km, 80000, None),
        ("brakes",         "Замена тормозных дисков задней оси",   "🛞", RuleMode.interval_km, 100000, None),
        ("brakes",         "Замена тормозного шланга",          "🔧", RuleMode.interval_km, 80000, None),
        # ---------- Кондиционер и отопление ----------
        ("climate",        "Диагностика системы кондиционирования", "❄️", RuleMode.interval_months, None, 24),
        ("climate",        "Диагностика системы отопления",     "🌡️", RuleMode.interval_months, None, 24),
        ("climate",        "Заправка автокондиционера",         "❄️", RuleMode.interval_months, None, 24),
        ("climate",        "Дезинфекция системы кондиционирования", "🧴", RuleMode.interval_months, None, 12),
        ("climate",        "Озонирование салона и кондиционера", "🌿", RuleMode.interval_months, None, 12),
        # ---------- Углы установки колёс ----------
        ("alignment",      "Проверка углов установки колёс",    "📐", RuleMode.interval_km, 20000, 12),
        ("alignment",      "Регулировка углов установки колёс", "📐", RuleMode.interval_km, 20000, 12),
        # ---------- Трансмиссия ----------
        ("transmission",   "Замена масла в АКПП (без снятия поддона)", "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Замена масла в АКПП (со снятием поддона)",  "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Замена масла в МКПП",               "⚙️", RuleMode.interval_km, 80000, None),
        ("transmission",   "Замена жидкости вариатора",         "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Замена масла в переднем редукторе", "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Замена масла в заднем редукторе",   "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Замена масла раздаточной коробки",  "⚙️", RuleMode.interval_km, 60000, None),
        ("transmission",   "Смазка шлицевых соединений и крестовин", "🛠️", RuleMode.interval_km, 60000, None),
        # ---------- Прочее ТО ----------
        ("spark_plugs",    "Замена свечей зажигания",           "⚡", RuleMode.interval_km, 30000, None),
        ("timing",         "Замена ремня ГРМ",                  "⏱️", RuleMode.interval_km, 90000, None),
        ("battery",        "Проверка аккумулятора",             "🔋", RuleMode.interval_months, None, 12),
        # ---------- Шиномонтаж ----------
        ("tires",          "Шиномонтаж (сезонная смена)",       "🆚", RuleMode.seasonal, None, None),
        ("tires",          "Шиномонтаж Run Flat",               "🆚", RuleMode.seasonal, None, None),
        ("tires",          "Шиномонтаж низкопрофильной резины", "🆚", RuleMode.seasonal, None, None),
        ("tires",          "Балансировка колёс",                "⚖️", RuleMode.interval_km, 15000, None),
        # ---------- Автомойка / детейлинг ----------
        ("wash",           "Мойка кузова",                      "🚿", RuleMode.interval_months, None, 1),
        ("wash",           "Мойка днища",                       "🧽", RuleMode.seasonal, None, None),
        ("interior",       "Химчистка салона",                  "🧴", RuleMode.interval_months, None, 12),
        ("detailing",      "Комплексный детейлинг",             "✨", RuleMode.seasonal, None, None),
        ("polish",         "Полировка кузова",                  "🪞", RuleMode.interval_months, None, 12),
        ("ceramic",        "Керамическое покрытие",             "💎", RuleMode.interval_months, None, 24),
        ("headlights",     "Полировка фар",                     "🔦", RuleMode.interval_months, None, 12),
        ("anti_corrosion", "Антикор днища",                     "🛡️", RuleMode.interval_months, None, 18),
        ("anti_corrosion", "Обработка арок",                    "🧱", RuleMode.interval_months, None, 18),
        # ---------- FIT SERVICE: расширение каталога ----------
        ("diagnostics",    "Сканирование ошибок автомобиля",    "🔌", RuleMode.interval_months, None, 12),
        ("diagnostics",    "Расширенная диагностика ДВС и электронных систем", "💻", RuleMode.interval_months, None, 12),
        ("diagnostics",    "Диагностика дизельного двигателя",  "💻", RuleMode.interval_months, None, 12),
        ("diagnostics",    "Комплексная диагностика ходовой части", "🔍", RuleMode.interval_months, None, 12),
        ("diagnostics",    "Диагностика системы охлаждения",    "🌡️", RuleMode.interval_months, None, 12),
        ("engine",         "Аппаратная прочистка форсунок",     "🌀", RuleMode.interval_km, 40000, None),
        ("fluids",         "Замена охлаждающей жидкости с промывкой", "🧪", RuleMode.interval_months, None, 36),
        ("suspension",     "Замена амортизатора передней подвески (сложная)", "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена пыльника/отбойника амортизатора (сложная)", "🔧", RuleMode.interval_km, 80000, None),
        ("suspension",     "Замена опоры стойки/амортизатора (сложная)", "🔧", RuleMode.interval_km, 80000, None),
        ("steering",       "Замена правой рулевой тяги",        "🔩", RuleMode.interval_km, 80000, None),
        ("brakes",         "Замена тормозных дисков",           "🛞", RuleMode.interval_km, 80000, None),
        ("brakes",         "Замена заднего тормозного шланга",  "🔧", RuleMode.interval_km, 80000, None),
        ("transmission",   "Замена масла в вариаторе (со снятием поддона)", "⚙️", RuleMode.interval_km, 60000, None),
        ("tires",          "Ремонт покрышки грибком",           "🩹", RuleMode.manual, None, None),
        ("tires",          "Ремонт покрышки жгутом",            "🩹", RuleMode.manual, None, None),
        ("tires",          "Установка вентиля бескамерной шины","🆚", RuleMode.manual, None, None),
        ("tires",          "Установка камеры колеса",           "🆚", RuleMode.manual, None, None),
        ("tires",          "Нанесение герметика на диск",       "🧴", RuleMode.manual, None, None),
        ("wash",           "Мойка «Стандарт»",                  "🚿", RuleMode.interval_months, None, 1),
        ("wash",           "Мойка «Экстра»",                    "🚿", RuleMode.interval_months, None, 1),
        ("wash",           "Мойка «Люкс»",                      "🚿", RuleMode.interval_months, None, 1),
        ("wash",           "Экспресс-мойка",                    "💦", RuleMode.interval_months, None, 1),
        ("wash",           "Мойка предпродажная",               "🚗", RuleMode.manual, None, None),
        ("wash",           "Мойка двигателя",                   "🔧", RuleMode.interval_months, None, 12),
        ("wash",           "Мойка двигателя двухэтапная",       "🔧", RuleMode.interval_months, None, 12),
        ("interior",       "Чистка салона пылесосом",           "🧹", RuleMode.interval_months, None, 3),
        ("interior",       "Уборка багажника",                  "🧹", RuleMode.interval_months, None, 3),
        ("interior",       "Протирка стёкол",                   "🪟", RuleMode.interval_months, None, 1),
        ("interior",       "Озонирование салона и кондиционера (AIR FIT)", "🌿", RuleMode.interval_months, None, 12),
        ("ceramic",        "Покрытие «Жидкое стекло»",          "💧", RuleMode.interval_months, None, 12),
        ("ceramic",        "Покрытие горячим жидким воском",    "🔥", RuleMode.interval_months, None, 6),
        ("ceramic",        "Нанесение жидкого воска",           "🕯️", RuleMode.interval_months, None, 3),
        ("ceramic",        "Обработка кузова жидким полимером (Hydro Shine)", "💎", RuleMode.interval_months, None, 12),
        ("ceramic",        "Гидрофобное покрытие лобового стекла", "🌧️", RuleMode.interval_months, None, 12),
        ("ceramic",        "Гидрофобное покрытие всех стёкол",  "🌧️", RuleMode.interval_months, None, 12),
        ("detailing",      "Чернение резины",                   "🖤", RuleMode.interval_months, None, 3),
        ("detailing",      "Проверка кузова перед покупкой",    "🔎", RuleMode.manual, None, None),
        ("detailing",      "Проверка лакокрасочного покрытия",  "🔎", RuleMode.manual, None, None),
        ("inspection",     "Осмотр вмятины перед ремонтом",     "👁️", RuleMode.manual, None, None),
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
    price: Optional[int] = None
    is_active: bool

    class Config:
        from_attributes = True


class TemplateUpdate(BaseModel):
    title: Optional[str] = None
    emoji: Optional[str] = None
    mode: Optional[RuleMode] = None
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None
    price: Optional[int] = None
    is_active: Optional[bool] = None


class TemplateCreate(BaseModel):
    service_type: ServiceType
    title: str
    emoji: str = "🔧"
    mode: RuleMode = RuleMode.both
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None
    price: Optional[int] = None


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
