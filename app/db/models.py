"""Модели БД. Ядро продукта — правило повторения и вычисляемое напоминание."""
import enum
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ServiceType(str, enum.Enum):
    """Категории работ. Исторически хранится в БД как строка — расширение безопасно."""

    # Автосервис
    oil = "oil"                        # замена масла и фильтра
    filters = "filters"                # воздушный/салонный фильтр
    brakes = "brakes"                  # тормозные колодки/диски
    tires = "tires"                    # шиномонтаж, сезонная смена
    fluids = "fluids"                  # антифриз, тормозная жидкость
    spark_plugs = "spark_plugs"        # свечи зажигания
    timing = "timing"                  # ремень/цепь ГРМ
    battery = "battery"                # АКБ
    suspension = "suspension"          # подвеска, амортизаторы
    diagnostics = "diagnostics"        # компьютерная диагностика
    inspection = "inspection"          # техосмотр / ТО
    climate = "climate"                # кондиционер, фреон
    transmission = "transmission"      # масло АКПП/МКПП
    # Детейлинг
    detailing = "detailing"            # комплексный детейлинг
    wash = "wash"                      # мойка / мойка днища
    polish = "polish"                  # полировка кузова
    ceramic = "ceramic"                # керамика / защитные покрытия
    interior = "interior"              # химчистка салона
    headlights = "headlights"          # полировка фар, бронирование
    engine = "engine"                  # прочистка заслонки, форсунки
    steering = "steering"              # рулевое управление
    alignment = "alignment"            # развал-схождение
    anti_corrosion = "anti_corrosion"  # антикор / днище


class RuleMode(str, enum.Enum):
    interval_km = "interval_km"
    interval_months = "interval_months"
    both = "both"        # что раньше
    seasonal = "seasonal"
    manual = "manual"


class ReminderStatus(str, enum.Enum):
    due = "due"
    sent = "sent"
    snoozed = "snoozed"
    done = "done"
    dismissed = "dismissed"


def _utcnow() -> datetime:
    return datetime.utcnow()


class User(Base):
    """Мастер — самозанятый. Привязка к Telegram."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_user_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    tg_username: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    digest_hour: Mapped[int] = mapped_column(Integer, default=9)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    clients: Mapped[List["Client"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    templates: Mapped[List["ServiceTemplate"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class ServiceTemplate(Base):
    """Настраиваемый мастером сценарий услуги (название, иконка, правило повторения)."""

    __tablename__ = "service_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    service_type: Mapped[ServiceType] = mapped_column(Enum(ServiceType, native_enum=False, length=32))
    title: Mapped[str] = mapped_column(String(64))
    emoji: Mapped[str] = mapped_column(String(8), default="🔧")
    mode: Mapped[RuleMode] = mapped_column(Enum(RuleMode, native_enum=False, length=16), default=RuleMode.both)
    interval_km: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    interval_months: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    price: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    owner: Mapped["User"] = relationship(back_populates="templates")


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[Optional[str]] = mapped_column(String(32), default=None)
    tg_username: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    notes: Mapped[Optional[str]] = mapped_column(Text, default=None)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    owner: Mapped["User"] = relationship(back_populates="clients")
    vehicles: Mapped[List["Vehicle"]] = relationship(back_populates="client", cascade="all, delete-orphan")
    services: Mapped[List["Service"]] = relationship(back_populates="client", cascade="all, delete-orphan")
    planned_visits: Mapped[List["PlannedVisit"]] = relationship(
        back_populates="client", cascade="all, delete-orphan", order_by="PlannedVisit.planned_for"
    )


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    make: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(64))
    year: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    plate: Mapped[Optional[str]] = mapped_column(String(16), default=None)
    current_mileage: Mapped[Optional[int]] = mapped_column(Integer, default=None)

    client: Mapped["Client"] = relationship(back_populates="vehicles")


class PlannedVisit(Base):
    """Запланированный будущий визит (зелёный/жёлтый в макете)."""

    __tablename__ = "planned_visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    service_type: Mapped[ServiceType] = mapped_column(Enum(ServiceType, native_enum=False, length=32))
    title: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    visit_group: Mapped[Optional[str]] = mapped_column(String(36), default=None, index=True)
    planned_for: Mapped[date] = mapped_column(Date)
    slot_note: Mapped[Optional[str]] = mapped_column(String(120), default=None)
    notes: Mapped[Optional[str]] = mapped_column(Text, default=None)
    price: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    client: Mapped["Client"] = relationship(back_populates="planned_visits")


class Service(Base):
    """Совершённый визит — источник для пересчёта следующего напоминания."""

    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    vehicle_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vehicles.id"), default=None)
    service_type: Mapped[ServiceType] = mapped_column(Enum(ServiceType, native_enum=False, length=32))
    title: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    done_at: Mapped[date] = mapped_column(Date)
    mileage: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    price: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    notes: Mapped[Optional[str]] = mapped_column(Text, default=None)
    # визит может содержать несколько услуг — объединяем их одним id
    visit_group: Mapped[Optional[str]] = mapped_column(String(36), default=None, index=True)

    client: Mapped["Client"] = relationship(back_populates="services")


class Rule(Base):
    """Правило повторения для клиента+авто+работы.

    client_id/vehicle_id могут быть NULL: правило переживает удаление клиента
    (услуги и правила не чистим при /reset).
    """

    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.id"), index=True, default=None)
    vehicle_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"), default=None, index=True)
    service_type: Mapped[ServiceType] = mapped_column(Enum(ServiceType, native_enum=False, length=32))
    mode: Mapped[RuleMode] = mapped_column(Enum(RuleMode, native_enum=False, length=16), default=RuleMode.both)
    interval_km: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    interval_months: Mapped[Optional[int]] = mapped_column(Integer, default=None)


class Reminder(Base):
    """Вычисленное напоминание. Создаётся движком по правилу."""

    __tablename__ = "reminders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rules.id"), default=None)
    due_at: Mapped[date] = mapped_column(Date)
    status: Mapped[ReminderStatus] = mapped_column(Enum(ReminderStatus, native_enum=False, length=16), default=ReminderStatus.due)
    message_text: Mapped[Optional[str]] = mapped_column(Text, default=None)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)


class VisitPart(Base):
    """Запчасть/деталь, использованная в визите (привязана к visit_group)."""

    __tablename__ = "visit_parts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    visit_group: Mapped[Optional[str]] = mapped_column(String(36), default=None, index=True)
    name: Mapped[str] = mapped_column(String(120))
    price: Mapped[Optional[int]] = mapped_column(Integer, default=None)


class MessageLog(Base):
    __tablename__ = "messages_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(16), default="telegram")
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
