from datetime import date, datetime, timezone
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SystemSetting(Base):
    """Configurable thresholds and forecasting parameters."""

    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    forecast_window_days: Mapped[int] = mapped_column(Integer, default=30)
    critical_days_threshold: Mapped[int] = mapped_column(Integer, default=3)
    high_days_threshold: Mapped[int] = mapped_column(Integer, default=7)
    moderate_days_threshold: Mapped[int] = mapped_column(Integer, default=15)
    expiry_alert_days: Mapped[int] = mapped_column(Integer, default=30)
    min_arrival_shelf_life_days: Mapped[int] = mapped_column(Integer, default=7)
    procurement_review_period_days: Mapped[int] = mapped_column(Integer, default=14)
    trend_adjustment_weight: Mapped[float] = mapped_column(Float, default=0.35)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Facility(Base):
    """Healthcare facility node in the supply network."""

    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    facility_type: Mapped[str] = mapped_column(String(80))
    address: Mapped[str] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    contact_name: Mapped[str] = mapped_column(String(120))
    contact_phone: Mapped[str] = mapped_column(String(40))
    contact_email: Mapped[str] = mapped_column(String(160))
    storage_capacity_units: Mapped[int] = mapped_column(Integer, default=10000)
    status: Mapped[str] = mapped_column(String(32), default="Active")
    supported_categories: Mapped[str] = mapped_column(Text, default="All")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    users: Mapped[list["User"]] = relationship(back_populates="facility")
    policies: Mapped[list["InventoryPolicy"]] = relationship(
        back_populates="facility", cascade="all, delete-orphan"
    )
    batches: Mapped[list["InventoryBatch"]] = relationship(
        back_populates="facility", cascade="all, delete-orphan"
    )


class FacilityRoute(Base):
    """Logistics distance, travel time, and transport constraints between facilities."""

    __tablename__ = "facility_routes"
    __table_args__ = (
        UniqueConstraint("from_facility_id", "to_facility_id", name="uq_facility_route"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    to_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    distance_km: Mapped[float] = mapped_column(Float)
    transit_hours: Mapped[float] = mapped_column(Float)
    cold_chain_supported: Mapped[bool] = mapped_column(Boolean, default=True)
    max_transfer_units: Mapped[int] = mapped_column(Integer, default=500)
    transport_mode: Mapped[str] = mapped_column(String(64), default="Dedicated Refrigerated Van")


class User(Base):
    """Authenticated user account with RBAC role and optional facility scope."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    role: Mapped[str] = mapped_column(String(48))
    facility_id: Mapped[int | None] = mapped_column(
        ForeignKey("facilities.id"), nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(256))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    facility: Mapped["Facility | None"] = relationship(back_populates="users")


class Medicine(Base):
    """Master medicine catalog definition."""

    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    medicine_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    generic_name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80), index=True)
    manufacturer: Mapped[str] = mapped_column(String(120))
    dosage: Mapped[str] = mapped_column(String(80))
    strength: Mapped[str] = mapped_column(String(80))
    unit_of_measurement: Mapped[str] = mapped_column(String(40))
    unit_cost: Mapped[float] = mapped_column(Float, default=10.0)
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)

    policies: Mapped[list["InventoryPolicy"]] = relationship(
        back_populates="medicine", cascade="all, delete-orphan"
    )
    batches: Mapped[list["InventoryBatch"]] = relationship(
        back_populates="medicine", cascade="all, delete-orphan"
    )


class InventoryPolicy(Base):
    """Facility-specific stock thresholds and supplier lead times per medicine."""

    __tablename__ = "inventory_policies"
    __table_args__ = (
        UniqueConstraint("facility_id", "medicine_id", name="uq_facility_medicine_policy"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    min_stock_threshold: Mapped[int] = mapped_column(Integer, default=20)
    safety_stock: Mapped[int] = mapped_column(Integer, default=10)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=5)
    primary_supplier: Mapped[str] = mapped_column(String(140), default="MedSource Pharma")

    facility: Mapped["Facility"] = relationship(back_populates="policies")
    medicine: Mapped["Medicine"] = relationship(back_populates="policies")


class InventoryBatch(Base):
    """Batch-level stock record supporting FEFO allocation and expiry intelligence."""

    __tablename__ = "inventory_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    batch_number: Mapped[str] = mapped_column(String(64), index=True)
    available_quantity: Mapped[int] = mapped_column(Integer, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0)
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    supplier: Mapped[str] = mapped_column(String(140))
    unit_cost: Mapped[float] = mapped_column(Float, default=10.0)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)

    facility: Mapped["Facility"] = relationship(back_populates="batches")
    medicine: Mapped["Medicine"] = relationship(back_populates="batches")


class ConsumptionLog(Base):
    """Historical and live daily medicine consumption events."""

    __tablename__ = "consumption_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    quantity_consumed: Mapped[float] = mapped_column(Float)
    consumption_date: Mapped[date] = mapped_column(Date, index=True)
    notes: Mapped[str] = mapped_column(String(255), default="")
    recorded_by: Mapped[str] = mapped_column(String(80), default="system")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PurchaseOrder(Base):
    """Incoming confirmed purchase orders and procurement plans."""

    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    supplier: Mapped[str] = mapped_column(String(140))
    unit_cost: Mapped[float] = mapped_column(Float, default=10.0)
    status: Mapped[str] = mapped_column(String(32), default="Draft")
    expected_delivery_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[str] = mapped_column(String(80), default="system")
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str] = mapped_column(String(255), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TransferProposal(Base):
    """Inter-facility stock redistribution transfer workflow."""

    __tablename__ = "transfer_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transfer_code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    source_facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    destination_facility_id: Mapped[int] = mapped_column(
        ForeignKey("facilities.id"), index=True
    )
    source_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("inventory_batches.id"), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="Pending Approval")
    estimated_transit_hours: Mapped[float] = mapped_column(Float, default=4.0)
    reason: Mapped[str] = mapped_column(Text, default="")
    expected_impact: Mapped[str] = mapped_column(Text, default="")
    requested_by: Mapped[str] = mapped_column(String(80))
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ActivityLog(Base):
    """Audit trail of inventory updates, consumption, transfers, and procurement actions."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    facility_id: Mapped[int | None] = mapped_column(
        ForeignKey("facilities.id"), nullable=True
    )
    actor: Mapped[str] = mapped_column(String(80), default="system")
    severity: Mapped[str] = mapped_column(String(24), default="info")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
