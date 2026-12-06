from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str
    role: str
    facility_id: int | None
    facility_name: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: str
    facility_id: int | None = None

    @field_validator("password")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        has_upper = any(c.isupper() for c in v)
        has_lower = any(c.islower() for c in v)
        has_digit = any(c.isdigit() for c in v)
        if not (has_upper and has_lower and has_digit):
            raise ValueError(
                "Password must contain uppercase, lowercase, and numeric characters."
            )
        return v


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = None
    facility_id: int | None = None
    is_active: bool | None = None


class FacilityCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    facility_type: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=2, max_length=255)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    contact_name: str = Field(min_length=2, max_length=120)
    contact_phone: str = Field(min_length=4, max_length=40)
    contact_email: str = Field(min_length=5, max_length=160)
    storage_capacity_units: int = Field(gt=0, le=10_000_000)
    status: str = "Active"
    supported_categories: str = "All"


class FacilityUpdate(BaseModel):
    name: str | None = None
    facility_type: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    storage_capacity_units: int | None = Field(default=None, gt=0)
    status: str | None = None
    supported_categories: str | None = None


class MedicineCreate(BaseModel):
    medicine_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    generic_name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    manufacturer: str = Field(min_length=2, max_length=120)
    dosage: str = Field(min_length=1, max_length=80)
    strength: str = Field(min_length=1, max_length=80)
    unit_of_measurement: str = Field(min_length=1, max_length=40)
    unit_cost: float = Field(gt=0)
    requires_cold_chain: bool = False


class BatchCreate(BaseModel):
    facility_id: int
    medicine_id: int
    batch_number: str = Field(min_length=2, max_length=64)
    available_quantity: int = Field(ge=0)
    reserved_quantity: int = Field(ge=0, default=0)
    expiry_date: date
    supplier: str = Field(min_length=2, max_length=140)
    unit_cost: float = Field(gt=0)
    min_stock_threshold: int | None = Field(default=None, ge=0)
    safety_stock: int | None = Field(default=None, ge=0)
    lead_time_days: int | None = Field(default=None, ge=1, le=90)

    @field_validator("reserved_quantity")
    @classmethod
    def check_reserved(cls, v: int, info) -> int:
        avail = info.data.get("available_quantity")
        if avail is not None and v > avail:
            raise ValueError("Reserved quantity cannot exceed available quantity.")
        return v


class BatchUpdate(BaseModel):
    available_quantity: int | None = Field(default=None, ge=0)
    reserved_quantity: int | None = Field(default=None, ge=0)
    expiry_date: date | None = None
    supplier: str | None = None
    min_stock_threshold: int | None = Field(default=None, ge=0)
    safety_stock: int | None = Field(default=None, ge=0)
    lead_time_days: int | None = Field(default=None, ge=1, le=90)


class RecordConsumptionRequest(BaseModel):
    facility_id: int
    medicine_id: int
    quantity: int = Field(gt=0)
    consumption_date: date | None = None
    notes: str = Field(default="", max_length=255)


class RecordIncomingStockRequest(BaseModel):
    facility_id: int
    medicine_id: int
    batch_number: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0)
    expiry_date: date
    supplier: str = Field(min_length=2, max_length=140)
    unit_cost: float = Field(gt=0)
    notes: str = Field(default="", max_length=255)


class TransferProposalCreate(BaseModel):
    medicine_id: int
    source_facility_id: int
    destination_facility_id: int
    source_batch_id: int | None = None
    quantity: int = Field(gt=0)
    reason: str = Field(default="", max_length=500)

    @field_validator("destination_facility_id")
    @classmethod
    def check_distinct_facilities(cls, v: int, info) -> int:
        if v == info.data.get("source_facility_id"):
            raise ValueError("Source and destination facilities must be different.")
        return v


class TransferQuantityAdjust(BaseModel):
    quantity: int = Field(gt=0)
    reason: str | None = None


class TransferActionRequest(BaseModel):
    action: str = Field(
        pattern="^(submit|approve|reject|dispatch|complete|cancel)$"
    )
    notes: str = Field(default="", max_length=255)


class PurchaseOrderCreate(BaseModel):
    facility_id: int
    medicine_id: int
    quantity: int = Field(gt=0)
    supplier: str = Field(min_length=2, max_length=140)
    unit_cost: float = Field(gt=0)
    expected_delivery_date: date
    notes: str = Field(default="", max_length=255)


class PurchaseOrderUpdate(BaseModel):
    quantity: int | None = Field(default=None, gt=0)
    supplier: str | None = None
    expected_delivery_date: date | None = None
    status: str | None = Field(
        default=None, pattern="^(Draft|Approved|Ordered|Received|Cancelled)$"
    )
    notes: str | None = None


class SystemSettingUpdate(BaseModel):
    forecast_window_days: int = Field(ge=7, le=90)
    critical_days_threshold: int = Field(ge=1, le=14)
    high_days_threshold: int = Field(ge=2, le=30)
    moderate_days_threshold: int = Field(ge=5, le=60)
    expiry_alert_days: int = Field(ge=7, le=120)
    min_arrival_shelf_life_days: int = Field(ge=1, le=60)
    procurement_review_period_days: int = Field(ge=7, le=60)
    trend_adjustment_weight: float = Field(ge=0.0, le=0.75)


class AIQuestionRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    facility_id: int | None = None
