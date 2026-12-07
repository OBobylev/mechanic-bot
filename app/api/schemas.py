"""Pydantic-схемы API."""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from app.db.models import ReminderStatus, RuleMode, ServiceType


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- Vehicles ----
class VehicleOut(ORMModel):
    id: int
    make: str
    model: str
    year: Optional[int] = None
    plate: Optional[str] = None
    current_mileage: Optional[int] = None


# ---- Planned visits ----
class PlannedVisitOut(ORMModel):
    id: int
    service_type: ServiceType
    planned_for: date
    slot_note: Optional[str] = None
    confirmed: bool


# ---- Services ----
class ServiceOut(ORMModel):
    id: int
    service_type: ServiceType
    done_at: date
    mileage: Optional[int] = None
    price: Optional[int] = None
    notes: Optional[str] = None


class ServiceCreate(BaseModel):
    service_type: ServiceType
    done_at: date
    vehicle_id: Optional[int] = None
    mileage: Optional[int] = None
    price: Optional[int] = None
    notes: Optional[str] = None


# ---- Clients ----
class ClientCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    tg_username: Optional[str] = None
    notes: Optional[str] = None


class ClientCard(ORMModel):
    id: int
    name: str
    phone: Optional[str] = None
    tg_username: Optional[str] = None
    notes: Optional[str] = None
    vehicles: List[VehicleOut] = []
    planned_visits: List[PlannedVisitOut] = []
    services: List[ServiceOut] = []


class ClientListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: Optional[str] = None
    tg_username: Optional[str] = None


# ---- Rules ----
class RuleOut(ORMModel):
    id: int
    service_type: ServiceType
    mode: RuleMode
    interval_km: Optional[int] = None
    interval_months: Optional[int] = None


# ---- Reminders ----
class ReminderOut(ORMModel):
    id: int
    client_id: int
    due_at: date
    status: ReminderStatus
    message_text: Optional[str] = None
    sent_at: Optional[datetime] = None


class ReminderWithClient(ReminderOut):
    client_name: str
    service_type: Optional[ServiceType] = None
    title: Optional[str] = None
    days_overdue: int = 0


class MessageUpdate(BaseModel):
    message_text: str
