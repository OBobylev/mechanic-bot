"""API сценариев услуг мастера (шаблоны правил повторения)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.tma import current_master
from app.db.models import RuleMode, ServiceTemplate, ServiceType, User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["templates"])

# Значения по умолчанию, если у мастера ещё нет своих сценариев
DEFAULTS = [
    ("oil", "Замена масла", "🛢️", RuleMode.both, 10000, 10),
    ("detailing", "Детейлинг", "✨", RuleMode.seasonal, None, None),
    ("anti_corrosion", "Антикор / днище", "🛡️", RuleMode.interval_months, None, 18),
    ("wash", "Мойка", "🧽", RuleMode.interval_months, None, 3),
]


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
    """Создаёт сценарии по умолчанию для мастера, если их ещё нет."""
    existing = db.query(ServiceTemplate).filter_by(owner_id=master.id).all()
    if existing:
        return existing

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
