"""API сценариев услуг мастера (шаблоны правил повторения)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.db.models import RuleMode, ServiceTemplate, ServiceType, User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["templates"])

LEGACY_TITLES = frozenset([
    'Антикор днища',
    'Аппаратная прочистка форсунок',
    'Балансировка колёс',
    'Гидрофобное покрытие всех стёкол',
    'Гидрофобное покрытие лобового стекла',
    'Дезинфекция системы кондиционирования',
    'Диагностика ДВС и электронных систем',
    'Диагностика дизельного двигателя',
    'Диагностика системы кондиционирования',
    'Диагностика системы отопления',
    'Диагностика системы охлаждения',
    'Диагностика тормозной системы',
    'Диагностика ходовой части',
    'Замена амортизатора передней подвески (сложная)',
    'Замена амортизаторов задней подвески',
    'Замена амортизаторов передней подвески',
    'Замена воздушного фильтра',
    'Замена жидкости ГУР',
    'Замена жидкости вариатора',
    'Замена заднего тормозного шланга',
    'Замена задних барабанных колодок',
    'Замена задних тормозных колодок',
    'Замена масла в АКПП (без снятия поддона)',
    'Замена масла в АКПП (со снятием поддона)',
    'Замена масла в МКПП',
    'Замена масла в вариаторе (со снятием поддона)',
    'Замена масла в заднем редукторе',
    'Замена масла в переднем редукторе',
    'Замена масла и масляного фильтра',
    'Замена масла раздаточной коробки',
    'Замена опоры стойки/амортизатора',
    'Замена опоры стойки/амортизатора (сложная)',
    'Замена охлаждающей жидкости',
    'Замена охлаждающей жидкости с промывкой',
    'Замена передних тормозных колодок',
    'Замена правой рулевой тяги',
    'Замена пружины/рессоры подвески',
    'Замена пыльника рулевой рейки',
    'Замена пыльника/отбойника амортизатора',
    'Замена пыльника/отбойника амортизатора (сложная)',
    'Замена ремня ГРМ',
    'Замена рулевой тяги',
    'Замена салонного фильтра',
    'Замена свечей зажигания',
    'Замена топливного фильтра',
    'Замена тормозного шланга',
    'Замена тормозной жидкости',
    'Замена тормозных дисков',
    'Замена тормозных дисков задней оси',
    'Замена тормозных дисков передней оси',
    'Заправка автокондиционера',
    'Керамическое покрытие',
    'Комплексная диагностика ходовой части',
    'Комплексный детейлинг',
    'Мойка «Люкс»',
    'Мойка «Стандарт»',
    'Мойка «Экстра»',
    'Мойка двигателя',
    'Мойка двигателя двухэтапная',
    'Мойка днища',
    'Мойка кузова',
    'Мойка предпродажная',
    'Нанесение герметика на диск',
    'Нанесение жидкого воска',
    'Обработка арок',
    'Обработка кузова жидким полимером (Hydro Shine)',
    'Озонирование салона и кондиционера',
    'Озонирование салона и кондиционера (AIR FIT)',
    'Осмотр вмятины перед ремонтом',
    'Покрытие «Жидкое стекло»',
    'Покрытие горячим жидким воском',
    'Полировка кузова',
    'Полировка фар',
    'Проверка аккумулятора',
    'Проверка кузова перед покупкой',
    'Проверка лакокрасочного покрытия',
    'Проверка углов установки колёс',
    'Протирка стёкол',
    'Прочистка дроссельной заслонки',
    'Прочистка форсунок',
    'Расширенная диагностика ДВС и электронных систем',
    'Регулировка углов установки колёс',
    'Ремонт покрышки грибком',
    'Ремонт покрышки жгутом',
    'Сканирование ошибок автомобиля',
    'Смазка шлицевых соединений и крестовин',
    'Технический осмотр транспортного средства',
    'Уборка багажника',
    'Установка вентиля бескамерной шины',
    'Установка камеры колеса',
    'Химчистка салона',
    'Чернение резины',
    'Чистка салона пылесосом',
    'Шиномонтаж (сезонная смена)',
    'Шиномонтаж Run Flat',
    'Шиномонтаж низкопрофильной резины',
    'Экспресс-мойка',
])


def build_defaults() -> List[tuple]:
    """Базовый каталог (30 услуг): ТО, мотор, тормоза, подвеска, ПО.
    Цены — средние по рынку для BMW (работа, без запчастей). Мастер может менять.
    """
    return [
        ("oil", 'Замена масла и масляного фильтра', "🛢️", RuleMode.both, 10000, 12, 4500),
        ("filters", 'Замена воздушного фильтра', "💨", RuleMode.interval_km, 15000, None, 1500),
        ("filters", 'Замена салонного фильтра', "🌬️", RuleMode.interval_km, 15000, None, 1800),
        ("filters", 'Замена топливного фильтра', "⛽", RuleMode.interval_km, 40000, None, 4500),
        ("fluids", 'Замена тормозной жидкости', "🧪", RuleMode.both, 30000, 24, 3500),
        ("fluids", 'Замена охлаждающей жидкости', "🧪", RuleMode.interval_months, None, 36, 5500),
        ("spark_plugs", 'Замена свечей зажигания', "⚡", RuleMode.interval_km, 40000, None, 6000),
        ("inspection", 'Плановое ТО', "📋", RuleMode.both, 15000, 12, 3500),
        ("engine", 'Компьютерная диагностика ДВС', "💻", RuleMode.interval_months, None, 12, 3000),
        ("engine", 'Прочистка дроссельной заслонки', "🌀", RuleMode.interval_km, 40000, None, 4500),
        ("engine", 'Прочистка форсунок', "💧", RuleMode.interval_km, 40000, None, 7000),
        ("timing", 'Замена цепи/ремня ГРМ', "⏱️", RuleMode.interval_km, 100000, None, 28000),
        ("battery", 'Проверка / замена АКБ', "🔋", RuleMode.interval_months, None, 12, 1500),
        ("brakes", 'Замена передних тормозных колодок', "🛞", RuleMode.interval_km, 40000, None, 5500),
        ("brakes", 'Замена задних тормозных колодок', "🛞", RuleMode.interval_km, 60000, None, 5000),
        ("brakes", 'Замена передних тормозных дисков', "🛞", RuleMode.interval_km, 80000, None, 9000),
        ("brakes", 'Замена задних тормозных дисков', "🛞", RuleMode.interval_km, 100000, None, 8000),
        ("brakes", 'Диагностика тормозной системы', "🛑", RuleMode.both, 20000, 12, 2000),
        ("suspension", 'Диагностика ходовой части', "🔍", RuleMode.both, 20000, 12, 2500),
        ("suspension", 'Замена амортизаторов (за ось)', "🔧", RuleMode.interval_km, 90000, None, 10000),
        ("suspension", 'Замена рычагов / сайлентблоков', "🔧", RuleMode.interval_km, 80000, None, 9000),
        ("suspension", 'Замена ступичного подшипника', "🔧", RuleMode.interval_km, 100000, None, 7500),
        ("steering", 'Замена рулевой тяги / наконечника', "🔩", RuleMode.interval_km, 80000, None, 4500),
        ("alignment", 'Развал-схождение', "📐", RuleMode.both, 20000, 12, 5000),
        ("transmission", 'Замена масла АКПП (ZF)', "⚙️", RuleMode.interval_km, 60000, None, 12000),
        ("transmission", 'Замена масла МКПП', "⚙️", RuleMode.interval_km, 80000, None, 5500),
        ("tires", 'Шиномонтаж (комплект)', "🆚", RuleMode.seasonal, None, None, 6000),
        ("climate", 'Заправка кондиционера', "❄️", RuleMode.interval_months, None, 24, 4500),
        ("diagnostics", 'Обновление ПО / программирование BMW', "💾", RuleMode.interval_months, None, 12, 8000),
        ("diagnostics", 'Кодирование скрытых функций', "⚙️", RuleMode.manual, None, None, 5000),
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
    """Приводит каталог мастера к базовым 30 услугам.

    - Старые каталожные услуги (LEGACY_TITLES) удаляются.
    - Недостающие из нового каталога — создаются с ценами.
    - Услуги, созданные мастером вручную (не из старого каталога), сохраняются.
    """
    existing = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()

    # 1) удаляем прежние каталожные услуги
    legacy_lower = {t.lower() for t in LEGACY_TITLES}
    for tpl in list(existing):
        if tpl.title.lower() in legacy_lower:
            db.delete(tpl)
    if existing:
        db.flush()

    # 2) создаём/дополняем новыми
    current = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()
    have = {t.title.lower() for t in current}
    next_order = max((t.sort_order for t in current), default=-1) + 1
    added = False
    for stype, title, emoji, mode, km, months, price in DEFAULTS:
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
                price=price,
                sort_order=next_order,
            )
        )
        next_order += 1
        added = True
    if added or existing:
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
