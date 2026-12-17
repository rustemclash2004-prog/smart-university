"""Pydantic-схемы: для каждого ресурса отдельно Create, Update и Response."""
import re
from datetime import date, datetime, time, timezone
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    value = value.strip().lower()
    if not EMAIL_RE.match(value):
        raise ValueError("Некорректный email")
    return value


def to_naive_utc(value: datetime) -> datetime:
    """Время с часовым поясом приводится к UTC; в БД хранится наивное UTC-время."""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ---

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


# --- Users ---

class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=72)
    # Администратора через публичную регистрацию создать нельзя
    role: Literal["student", "teacher"] = "student"

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class UserRoleUpdate(BaseModel):
    role: Literal["student", "teacher", "admin", "vice_rector"]


class UserResponse(ORMModel):
    id: int
    email: str
    role: str


class UserProfileUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    department: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)


class UserProfileResponse(UserProfileUpdate, ORMModel):
    id: int
    user_id: int


# --- Laboratories ---

class LaboratoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    room_number: str = Field(min_length=1, max_length=50)
    description: Optional[str] = None


class LaboratoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    room_number: Optional[str] = Field(default=None, min_length=1, max_length=50)
    description: Optional[str] = None


class LaboratoryResponse(LaboratoryCreate, ORMModel):
    id: int


# --- Equipment ---

class EquipmentStatusResponse(ORMModel):
    id: int
    code: str
    name: str
    is_bookable: bool


class EquipmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    serial_number: Optional[str] = Field(default=None, max_length=100)
    lab_id: Optional[int] = None
    status_id: Optional[int] = None


class EquipmentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    serial_number: Optional[str] = Field(default=None, max_length=100)
    lab_id: Optional[int] = None
    status_id: Optional[int] = None


class EquipmentResponse(EquipmentCreate, ORMModel):
    id: int


# --- Maintenance ---

class MaintenanceCreate(BaseModel):
    start_time: datetime
    end_time: datetime
    description: Optional[str] = None

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return to_naive_utc(value)


class MaintenanceResponse(ORMModel):
    id: int
    equipment_id: int
    start_time: datetime
    end_time: datetime
    description: Optional[str] = None
    created_by: Optional[int] = None


# --- Reservations ---

class ReservationCreate(BaseModel):
    # Без токена user_id обязателен; с токеном берётся из токена
    user_id: Optional[int] = None
    equipment_id: int
    start_time: datetime
    end_time: datetime
    purpose: Optional[str] = Field(default=None, max_length=500)

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return to_naive_utc(value)


class ReservationReschedule(BaseModel):
    start_time: datetime
    end_time: datetime

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return to_naive_utc(value)


class DecisionPayload(BaseModel):
    """Решение на своём шаге согласования: approved (согласовать) или rejected (отклонить)."""

    status: Literal["approved", "rejected"]
    comment: Optional[str] = Field(default=None, max_length=1000)


class ApprovalResponse(ORMModel):
    id: int
    step: int
    role: str
    action: str
    decided_by: int
    decided_by_email: Optional[str] = None
    comment: Optional[str] = None
    created_at: datetime


class ReservationResponse(ORMModel):
    id: int
    user_id: int
    equipment_id: int
    start_time: datetime
    end_time: datetime
    purpose: Optional[str] = None
    status: str
    user_email: Optional[str] = None
    awaiting_role: Optional[str] = None
    approvals: List[ApprovalResponse] = []


# --- Availability ---

class TimeSlot(BaseModel):
    start: datetime
    end: datetime


class BusySlot(TimeSlot):
    status: str


class AvailabilityResponse(BaseModel):
    equipment_id: int
    day: date
    utc_offset_hours: int
    work_start: time
    work_end: time
    busy: List[BusySlot]
    free: List[TimeSlot]


# --- Notifications ---

class NotificationCreate(BaseModel):
    user_id: int
    message: str = Field(min_length=1)


class NotificationResponse(ORMModel):
    id: int
    user_id: int
    message: str
    created_at: datetime


# --- Statistics ---

class EquipmentUsage(BaseModel):
    equipment_id: int
    equipment_name: str
    reservations_count: int
    booked_hours: float
    available_hours: float
    idle_hours: float
    utilization_percent: float


class UsageReport(BaseModel):
    date_from: date
    date_to: date
    items: List[EquipmentUsage]
    total_booked_hours: float
    average_utilization_percent: float


# --- Service requests (обращения) ---

RequestType = Literal["software_install", "new_equipment", "repair", "access", "other"]
Priority = Literal["low", "normal", "high", "urgent"]


class ServiceRequestCreate(BaseModel):
    request_type: RequestType
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=5000)
    priority: Priority = "normal"
    equipment_id: Optional[int] = None
    lab_id: Optional[int] = None
    estimated_cost: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)


class ProgressPayload(BaseModel):
    status: Literal["in_progress", "done"]
    resolution: Optional[str] = Field(default=None, max_length=2000)


class ServiceRequestResponse(ORMModel):
    id: int
    user_id: int
    request_type: str
    title: str
    description: str
    priority: str
    equipment_id: Optional[int] = None
    lab_id: Optional[int] = None
    estimated_cost: Optional[int] = None
    status: str
    resolution: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    user_email: Optional[str] = None
    awaiting_role: Optional[str] = None
    approvals: List[ApprovalResponse] = []


class RequestTypeInfo(BaseModel):
    code: str
    title: str
    chain: List[str]
