"""ORM-модели (SQLAlchemy 2.0, типизированные Mapped-аннотации).

Связи:
  users 1:1 user_profiles          laboratories 1:N equipment
  equipment_statuses 1:N equipment equipment 1:N reservations / maintenance
  users 1:N reservations           users 1:N notifications
  laboratories M:N users (laboratory_managers)
  users 1:N service_requests       approvals: журнал решений по броням и обращениям
"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.services.scheduling import utcnow

# Ассоциативная таблица M:N «ответственные за лабораторию»
laboratory_managers = Table(
    "laboratory_managers",
    Base.metadata,
    Column("laboratory_id", ForeignKey("laboratories.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('student', 'teacher', 'admin', 'vice_rector')", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="student")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    profile: Mapped[Optional["UserProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    reservations: Mapped[List["Reservation"]] = relationship(back_populates="user")
    notifications: Mapped[List["Notification"]] = relationship(back_populates="user")
    managed_laboratories: Mapped[List["Laboratory"]] = relationship(
        secondary=laboratory_managers, back_populates="managers"
    )


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    full_name: Mapped[str] = mapped_column(String(255))
    department: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    user: Mapped["User"] = relationship(back_populates="profile")


class Laboratory(Base):
    __tablename__ = "laboratories"
    __table_args__ = (UniqueConstraint("name", "room_number", name="uq_laboratories_name_room"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    room_number: Mapped[str] = mapped_column(String(50))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    equipment_items: Mapped[List["Equipment"]] = relationship(back_populates="laboratory")
    managers: Mapped[List["User"]] = relationship(secondary=laboratory_managers, back_populates="managed_laboratories")


class EquipmentStatus(Base):
    """Справочник технических состояний оборудования."""

    __tablename__ = "equipment_statuses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    is_bookable: Mapped[bool] = mapped_column(Boolean, default=True)

    equipment_items: Mapped[List["Equipment"]] = relationship(back_populates="status")


class Equipment(Base):
    __tablename__ = "equipment"
    __table_args__ = (UniqueConstraint("serial_number", name="uq_equipment_serial_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    serial_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    lab_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.id"), nullable=True, index=True)
    status_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment_statuses.id"), nullable=True)

    laboratory: Mapped[Optional["Laboratory"]] = relationship(back_populates="equipment_items")
    status: Mapped[Optional["EquipmentStatus"]] = relationship(back_populates="equipment_items")
    reservations: Mapped[List["Reservation"]] = relationship(back_populates="equipment")
    maintenance_records: Mapped[List["Maintenance"]] = relationship(back_populates="equipment")


class Maintenance(Base):
    """Плановое обслуживание: в это время оборудование нельзя бронировать."""

    __tablename__ = "maintenance"
    __table_args__ = (CheckConstraint("end_time > start_time", name="ck_maintenance_period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    equipment: Mapped["Equipment"] = relationship(back_populates="maintenance_records")


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_reservations_period"),
        CheckConstraint(
            "status IN ('pending', 'admin_approved', 'approved', 'rejected', 'cancelled')", name="ck_reservations_status"
        ),
        Index("ix_reservations_equipment_period", "equipment_id", "start_time", "end_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"))
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    purpose: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="reservations")
    equipment: Mapped["Equipment"] = relationship(back_populates="reservations")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="notifications")


class ServiceRequest(Base):
    """Обращение: установка ПО, закупка оборудования, ремонт, доступ и т.д."""

    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('software_install', 'new_equipment', 'repair', 'access', 'other')",
            name="ck_service_requests_type",
        ),
        CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_service_requests_priority"),
        CheckConstraint(
            "status IN ('pending', 'admin_approved', 'approved', 'rejected', 'in_progress', 'done', 'cancelled')",
            name="ck_service_requests_status",
        ),
        Index("ix_service_requests_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    equipment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment.id"), nullable=True)
    lab_id: Mapped[Optional[int]] = mapped_column(ForeignKey("laboratories.id"), nullable=True)
    estimated_cost: Mapped[Optional[int]] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    resolution: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Approval(Base):
    """Журнал решений по шагам согласования (кто, когда, что решил и почему)."""

    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint("subject_type IN ('reservation', 'request')", name="ck_approvals_subject"),
        CheckConstraint("action IN ('approved', 'rejected', 'reset')", name="ck_approvals_action"),
        Index("ix_approvals_subject", "subject_type", "subject_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[int] = mapped_column()
    step: Mapped[int] = mapped_column()
    role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(10))
    decided_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
