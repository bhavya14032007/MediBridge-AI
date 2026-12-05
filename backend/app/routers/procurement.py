import uuid
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ActivityLog,
    Facility,
    InventoryBatch,
    Medicine,
    PurchaseOrder,
    User,
)
from app.schemas import PurchaseOrderCreate, PurchaseOrderUpdate
from app.security import (
    ROLE_FACILITY_ADMIN,
    ROLE_INVENTORY_OPERATOR,
    ROLE_SUPPLY_MANAGER,
    ROLE_SYSTEM_ADMIN,
    ensure_facility_scope,
    get_current_user,
    require_roles,
)
from app.services.analytics import compute_supply_intelligence

router = APIRouter(prefix="/api/procurement", tags=["Intelligent Procurement Planning"])


@router.get("/plan")
def get_procurement_plan(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = (
        current_user.facility_id
        if current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
        else facility_id
    )
    intel = compute_supply_intelligence(db, facility_id=eff_fac)
    return {
        "plans": intel["procurement_plans"],
        "total_estimated_cost": round(
            sum(p["estimated_purchasing_cost"] for p in intel["procurement_plans"]), 2
        ),
        "settings": intel["settings"],
    }


@router.get("/orders")
def list_purchase_orders(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = (
        current_user.facility_id
        if current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
        else facility_id
    )
    q = db.query(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())
    if eff_fac is not None:
        q = q.filter(PurchaseOrder.facility_id == eff_fac)

    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}

    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "facility_id": po.facility_id,
            "facility_name": facilities[po.facility_id].name if po.facility_id in facilities else "Facility",
            "medicine_id": po.medicine_id,
            "medicine_name": medicines[po.medicine_id].name if po.medicine_id in medicines else "Medicine",
            "unit_of_measurement": medicines[po.medicine_id].unit_of_measurement if po.medicine_id in medicines else "units",
            "quantity": po.quantity,
            "supplier": po.supplier,
            "unit_cost": po.unit_cost,
            "total_cost": round(po.quantity * po.unit_cost, 2),
            "status": po.status,
            "expected_delivery_date": po.expected_delivery_date.isoformat(),
            "created_by": po.created_by,
            "approved_by": po.approved_by,
            "notes": po.notes,
            "created_at": po.created_at.isoformat(),
        }
        for po in q.all()
    ]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    current_user: User = Depends(
        require_roles(ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER, ROLE_FACILITY_ADMIN)
    ),
    db: Session = Depends(get_db),
):
    ensure_facility_scope(current_user, payload.facility_id)
    fac = db.get(Facility, payload.facility_id)
    med = db.get(Medicine, payload.medicine_id)
    if not fac or not med:
        raise HTTPException(status_code=404, detail="Facility or medicine not found.")

    po_number = f"PO-{date.today().strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"
    initial_status = (
        "Approved"
        if current_user.role in (ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER)
        else "Draft"
    )
    po = PurchaseOrder(
        po_number=po_number,
        facility_id=fac.id,
        medicine_id=med.id,
        quantity=payload.quantity,
        supplier=payload.supplier.strip(),
        unit_cost=payload.unit_cost,
        status=initial_status,
        expected_delivery_date=payload.expected_delivery_date,
        created_by=current_user.username,
        approved_by=current_user.username if initial_status == "Approved" else None,
        notes=payload.notes,
        is_demo=False,
    )
    db.add(po)
    db.add(
        ActivityLog(
            event_type="procurement",
            title=f"Purchase Order Created: {po_number}",
            description=f"{payload.quantity} {med.unit_of_measurement} of {med.name} for {fac.name} ({initial_status}).",
            facility_id=fac.id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(po)
    return po


@router.patch("/orders/{order_id}")
def update_purchase_order(
    order_id: int,
    payload: PurchaseOrderUpdate,
    current_user: User = Depends(
        require_roles(ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER, ROLE_FACILITY_ADMIN)
    ),
    db: Session = Depends(get_db),
):
    po = db.get(PurchaseOrder, order_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    ensure_facility_scope(current_user, po.facility_id)

    if payload.status in ("Approved", "Ordered"):
        if current_user.role not in (ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER):
            raise HTTPException(
                status_code=403,
                detail="Only System Administrators or Supply Chain Managers may approve or place purchase orders.",
            )
        po.approved_by = current_user.username

    if payload.quantity is not None:
        po.quantity = payload.quantity
    if payload.supplier is not None:
        po.supplier = payload.supplier.strip()
    if payload.expected_delivery_date is not None:
        po.expected_delivery_date = payload.expected_delivery_date
    if payload.notes is not None:
        po.notes = payload.notes

    if payload.status is not None and payload.status != po.status:
        if payload.status == "Received" and po.status != "Received":
            # Add incoming inventory batch upon receipt
            med = db.get(Medicine, po.medicine_id)
            batch = InventoryBatch(
                facility_id=po.facility_id,
                medicine_id=po.medicine_id,
                batch_number=f"{po.po_number}-B1",
                available_quantity=po.quantity,
                reserved_quantity=0,
                expiry_date=date.fromordinal(date.today().toordinal() + 180),
                supplier=po.supplier,
                unit_cost=po.unit_cost,
                last_updated=datetime.now(timezone.utc),
                is_demo=False,
            )
            db.add(batch)
            db.add(
                ActivityLog(
                    event_type="procurement",
                    title=f"PO Received into Inventory: {po.po_number}",
                    description=f"+{po.quantity} units of {med.name if med else 'Medicine'} added to inventory.",
                    facility_id=po.facility_id,
                    actor=current_user.username,
                    severity="success",
                )
            )
        po.status = payload.status

    db.commit()
    db.refresh(po)
    return po
