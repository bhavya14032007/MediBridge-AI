from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ActivityLog,
    ConsumptionLog,
    Facility,
    InventoryBatch,
    InventoryPolicy,
    Medicine,
    User,
)
from app.schemas import (
    BatchCreate,
    BatchUpdate,
    MedicineCreate,
    RecordConsumptionRequest,
    RecordIncomingStockRequest,
)
from app.security import (
    ROLE_FACILITY_ADMIN,
    ROLE_INVENTORY_OPERATOR,
    ROLE_SUPPLY_MANAGER,
    ROLE_SYSTEM_ADMIN,
    ensure_facility_scope,
    get_current_user,
    require_roles,
)

router = APIRouter(prefix="/api/inventory", tags=["Inventory Management"])


@router.get("/medicines")
def list_medicines(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(Medicine).order_by(Medicine.name.asc()).all()


@router.post("/medicines", status_code=status.HTTP_201_CREATED)
def create_medicine(
    payload: MedicineCreate,
    current_user: User = Depends(
        require_roles(ROLE_SYSTEM_ADMIN, ROLE_FACILITY_ADMIN, ROLE_SUPPLY_MANAGER)
    ),
    db: Session = Depends(get_db),
):
    if (
        db.query(Medicine)
        .filter(Medicine.medicine_code == payload.medicine_code.strip())
        .first()
    ):
        raise HTTPException(status_code=409, detail="Medicine ID / code already exists.")

    med = Medicine(**payload.model_dump(), is_demo=False)
    db.add(med)
    db.add(
        ActivityLog(
            event_type="inventory",
            title=f"New Medicine Cataloged: {med.name}",
            description=f"{med.medicine_code} ({med.generic_name}) added by {current_user.username}.",
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(med)
    return med


@router.get("/records")
def list_inventory_records(
    facility_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    expiry_window: str | None = Query(default=None),
    stock_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    eff_fac = (
        current_user.facility_id
        if current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
        else facility_id
    )

    batches_q = db.query(InventoryBatch).order_by(InventoryBatch.expiry_date.asc())
    if eff_fac is not None:
        batches_q = batches_q.filter(InventoryBatch.facility_id == eff_fac)

    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    policies = {
        (p.facility_id, p.medicine_id): p for p in db.query(InventoryPolicy).all()
    }

    records = []
    for b in batches_q.all():
        fac = facilities.get(b.facility_id)
        med = medicines.get(b.medicine_id)
        if not fac or not med:
            continue

        pol = policies.get((b.facility_id, b.medicine_id))
        min_t = pol.min_stock_threshold if pol else 20
        safety = pol.safety_stock if pol else 10
        lead = pol.lead_time_days if pol else 5

        usable = max(0, b.available_quantity - b.reserved_quantity)
        days_to_exp = (b.expiry_date - today).days

        if days_to_exp < 0:
            exp_status = "Expired"
        elif days_to_exp <= 7:
            exp_status = "0-7 days"
        elif days_to_exp <= 15:
            exp_status = "8-15 days"
        elif days_to_exp <= 30:
            exp_status = "16-30 days"
        elif days_to_exp <= 60:
            exp_status = "31-60 days"
        else:
            exp_status = ">60 days"

        if usable == 0:
            status_label = "Out of Stock"
        elif usable <= safety:
            status_label = "Critical"
        elif usable < min_t:
            status_label = "Low Stock"
        else:
            status_label = "Healthy"

        if category and category != "All" and med.category != category:
            continue
        if expiry_window and expiry_window != "All" and exp_status != expiry_window:
            continue
        if stock_status and stock_status != "All" and status_label != stock_status:
            continue
        if search:
            q = search.strip().lower()
            if (
                q not in med.name.lower()
                and q not in med.generic_name.lower()
                and q not in med.medicine_code.lower()
                and q not in b.batch_number.lower()
                and q not in fac.name.lower()
            ):
                continue

        records.append(
            {
                "batch_id": b.id,
                "medicine_id": med.id,
                "medicine_code": med.medicine_code,
                "medicine_name": med.name,
                "generic_name": med.generic_name,
                "category": med.category,
                "manufacturer": med.manufacturer,
                "dosage": med.dosage,
                "strength": med.strength,
                "unit_of_measurement": med.unit_of_measurement,
                "unit_cost": b.unit_cost,
                "requires_cold_chain": med.requires_cold_chain,
                "facility_id": fac.id,
                "facility_code": fac.code,
                "facility_name": fac.name,
                "available_quantity": b.available_quantity,
                "reserved_quantity": b.reserved_quantity,
                "usable_quantity": usable,
                "min_stock_threshold": min_t,
                "safety_stock": safety,
                "lead_time_days": lead,
                "batch_number": b.batch_number,
                "expiry_date": b.expiry_date.isoformat(),
                "days_until_expiry": days_to_exp,
                "expiry_window": exp_status,
                "stock_status": status_label,
                "supplier": b.supplier,
                "last_updated": b.last_updated.isoformat(),
                "is_demo": b.is_demo,
            }
        )

    return records


@router.get("/detail/{facility_id}/{medicine_id}")
def get_medicine_facility_detail(
    facility_id: int,
    medicine_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fac = db.get(Facility, facility_id)
    med = db.get(Medicine, medicine_id)
    if not fac or not med:
        raise HTTPException(status_code=404, detail="Facility or medicine not found.")

    pol = (
        db.query(InventoryPolicy)
        .filter(
            InventoryPolicy.facility_id == facility_id,
            InventoryPolicy.medicine_id == medicine_id,
        )
        .first()
    )
    batches = (
        db.query(InventoryBatch)
        .filter(
            InventoryBatch.facility_id == facility_id,
            InventoryBatch.medicine_id == medicine_id,
        )
        .order_by(InventoryBatch.expiry_date.asc())
        .all()
    )
    cutoff = date.today() - timedelta(days=59)
    logs = (
        db.query(ConsumptionLog)
        .filter(
            ConsumptionLog.facility_id == facility_id,
            ConsumptionLog.medicine_id == medicine_id,
            ConsumptionLog.consumption_date >= cutoff,
        )
        .order_by(ConsumptionLog.consumption_date.asc())
        .all()
    )

    return {
        "facility": {"id": fac.id, "code": fac.code, "name": fac.name},
        "medicine": {
            "id": med.id,
            "medicine_code": med.medicine_code,
            "name": med.name,
            "generic_name": med.generic_name,
            "category": med.category,
            "manufacturer": med.manufacturer,
            "dosage": med.dosage,
            "strength": med.strength,
            "unit_of_measurement": med.unit_of_measurement,
            "unit_cost": med.unit_cost,
            "requires_cold_chain": med.requires_cold_chain,
        },
        "policy": {
            "min_stock_threshold": pol.min_stock_threshold if pol else 20,
            "safety_stock": pol.safety_stock if pol else 10,
            "lead_time_days": pol.lead_time_days if pol else 5,
            "primary_supplier": pol.primary_supplier if pol else "MedSource Pharma",
        },
        "batches": [
            {
                "id": b.id,
                "batch_number": b.batch_number,
                "available_quantity": b.available_quantity,
                "reserved_quantity": b.reserved_quantity,
                "usable_quantity": max(0, b.available_quantity - b.reserved_quantity),
                "expiry_date": b.expiry_date.isoformat(),
                "days_until_expiry": (b.expiry_date - date.today()).days,
                "supplier": b.supplier,
                "last_updated": b.last_updated.isoformat(),
            }
            for b in batches
        ],
        "consumption_history": [
            {
                "id": l.id,
                "date": l.consumption_date.isoformat(),
                "quantity": l.quantity_consumed,
                "notes": l.notes,
                "recorded_by": l.recorded_by,
            }
            for l in logs
        ],
    }


@router.post("/batches", status_code=status.HTTP_201_CREATED)
def add_inventory_batch(
    payload: BatchCreate,
    current_user: User = Depends(
        require_roles(
            ROLE_SYSTEM_ADMIN,
            ROLE_FACILITY_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_INVENTORY_OPERATOR,
        )
    ),
    db: Session = Depends(get_db),
):
    ensure_facility_scope(current_user, payload.facility_id)
    fac = db.get(Facility, payload.facility_id)
    med = db.get(Medicine, payload.medicine_id)
    if not fac or not med:
        raise HTTPException(status_code=404, detail="Facility or medicine not found.")

    pol = (
        db.query(InventoryPolicy)
        .filter(
            InventoryPolicy.facility_id == payload.facility_id,
            InventoryPolicy.medicine_id == payload.medicine_id,
        )
        .first()
    )
    if not pol:
        pol = InventoryPolicy(
            facility_id=payload.facility_id,
            medicine_id=payload.medicine_id,
            min_stock_threshold=payload.min_stock_threshold or 20,
            safety_stock=payload.safety_stock or 10,
            lead_time_days=payload.lead_time_days or 5,
            primary_supplier=payload.supplier,
        )
        db.add(pol)
    else:
        if payload.min_stock_threshold is not None:
            pol.min_stock_threshold = payload.min_stock_threshold
        if payload.safety_stock is not None:
            pol.safety_stock = payload.safety_stock
        if payload.lead_time_days is not None:
            pol.lead_time_days = payload.lead_time_days

    batch = InventoryBatch(
        facility_id=payload.facility_id,
        medicine_id=payload.medicine_id,
        batch_number=payload.batch_number.strip(),
        available_quantity=payload.available_quantity,
        reserved_quantity=payload.reserved_quantity,
        expiry_date=payload.expiry_date,
        supplier=payload.supplier.strip(),
        unit_cost=payload.unit_cost,
        last_updated=datetime.now(timezone.utc),
        is_demo=False,
    )
    db.add(batch)
    db.add(
        ActivityLog(
            event_type="inventory",
            title=f"Batch Added: {med.name} ({batch.batch_number})",
            description=f"{batch.available_quantity} {med.unit_of_measurement} added at {fac.name} by {current_user.username}.",
            facility_id=fac.id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(batch)
    return batch


@router.patch("/batches/{batch_id}")
def update_inventory_batch(
    batch_id: int,
    payload: BatchUpdate,
    current_user: User = Depends(
        require_roles(
            ROLE_SYSTEM_ADMIN,
            ROLE_FACILITY_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_INVENTORY_OPERATOR,
        )
    ),
    db: Session = Depends(get_db),
):
    batch = db.get(InventoryBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Inventory batch not found.")
    ensure_facility_scope(current_user, batch.facility_id)

    new_avail = (
        payload.available_quantity
        if payload.available_quantity is not None
        else batch.available_quantity
    )
    new_res = (
        payload.reserved_quantity
        if payload.reserved_quantity is not None
        else batch.reserved_quantity
    )
    if new_res > new_avail:
        raise HTTPException(
            status_code=400, detail="Reserved quantity cannot exceed available quantity."
        )

    batch.available_quantity = new_avail
    batch.reserved_quantity = new_res
    if payload.expiry_date is not None:
        batch.expiry_date = payload.expiry_date
    if payload.supplier is not None:
        batch.supplier = payload.supplier.strip()
    batch.last_updated = datetime.now(timezone.utc)

    pol = (
        db.query(InventoryPolicy)
        .filter(
            InventoryPolicy.facility_id == batch.facility_id,
            InventoryPolicy.medicine_id == batch.medicine_id,
        )
        .first()
    )
    if pol:
        if payload.min_stock_threshold is not None:
            pol.min_stock_threshold = payload.min_stock_threshold
        if payload.safety_stock is not None:
            pol.safety_stock = payload.safety_stock
        if payload.lead_time_days is not None:
            pol.lead_time_days = payload.lead_time_days

    med = db.get(Medicine, batch.medicine_id)
    fac = db.get(Facility, batch.facility_id)
    db.add(
        ActivityLog(
            event_type="inventory",
            title=f"Stock Updated: {med.name if med else 'Medicine'}",
            description=f"Batch {batch.batch_number} at {fac.name if fac else 'Facility'} updated to {batch.available_quantity} available ({batch.reserved_quantity} reserved).",
            facility_id=batch.facility_id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(batch)
    return batch


@router.post("/consume")
def record_consumption(
    payload: RecordConsumptionRequest,
    current_user: User = Depends(
        require_roles(
            ROLE_SYSTEM_ADMIN,
            ROLE_FACILITY_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_INVENTORY_OPERATOR,
        )
    ),
    db: Session = Depends(get_db),
):
    """Deduct stock using strict FEFO batch ordering and log historical consumption."""
    ensure_facility_scope(current_user, payload.facility_id)
    today = date.today()
    cdate = payload.consumption_date or today

    fac = db.get(Facility, payload.facility_id)
    med = db.get(Medicine, payload.medicine_id)
    if not fac or not med:
        raise HTTPException(status_code=404, detail="Facility or medicine not found.")

    batches = (
        db.query(InventoryBatch)
        .filter(
            InventoryBatch.facility_id == payload.facility_id,
            InventoryBatch.medicine_id == payload.medicine_id,
            InventoryBatch.expiry_date >= today,
        )
        .order_by(InventoryBatch.expiry_date.asc())
        .all()
    )

    total_usable = sum(max(0, b.available_quantity - b.reserved_quantity) for b in batches)
    if payload.quantity > total_usable:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient usable non-expired stock ({total_usable} available) for consumption of {payload.quantity}.",
        )

    remaining_to_deduct = payload.quantity
    deducted_batches = []
    for b in batches:
        usable = max(0, b.available_quantity - b.reserved_quantity)
        if usable <= 0:
            continue
        take = min(usable, remaining_to_deduct)
        b.available_quantity -= take
        b.last_updated = datetime.now(timezone.utc)
        remaining_to_deduct -= take
        deducted_batches.append(f"{b.batch_number} (-{take})")
        if remaining_to_deduct == 0:
            break

    log = ConsumptionLog(
        facility_id=payload.facility_id,
        medicine_id=payload.medicine_id,
        quantity_consumed=float(payload.quantity),
        consumption_date=cdate,
        notes=payload.notes or "Dispensed via FEFO consumption entry",
        recorded_by=current_user.username,
        is_demo=False,
    )
    db.add(log)
    db.add(
        ActivityLog(
            event_type="consumption",
            title=f"Consumption Recorded: {med.name}",
            description=f"{payload.quantity} {med.unit_of_measurement} consumed at {fac.name} (FEFO: {', '.join(deducted_batches)}).",
            facility_id=fac.id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    return {
        "message": "Consumption recorded using FEFO batch order.",
        "deducted_batches": deducted_batches,
        "remaining_usable": total_usable - payload.quantity,
    }


@router.post("/incoming")
def record_incoming_stock(
    payload: RecordIncomingStockRequest,
    current_user: User = Depends(
        require_roles(
            ROLE_SYSTEM_ADMIN,
            ROLE_FACILITY_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_INVENTORY_OPERATOR,
        )
    ),
    db: Session = Depends(get_db),
):
    ensure_facility_scope(current_user, payload.facility_id)
    fac = db.get(Facility, payload.facility_id)
    med = db.get(Medicine, payload.medicine_id)
    if not fac or not med:
        raise HTTPException(status_code=404, detail="Facility or medicine not found.")
    if payload.expiry_date <= date.today():
        raise HTTPException(
            status_code=400, detail="Incoming stock batch expiry date must be in the future."
        )

    existing_batch = (
        db.query(InventoryBatch)
        .filter(
            InventoryBatch.facility_id == payload.facility_id,
            InventoryBatch.medicine_id == payload.medicine_id,
            InventoryBatch.batch_number == payload.batch_number.strip(),
        )
        .first()
    )
    if existing_batch:
        existing_batch.available_quantity += payload.quantity
        existing_batch.expiry_date = payload.expiry_date
        existing_batch.supplier = payload.supplier.strip()
        existing_batch.unit_cost = payload.unit_cost
        existing_batch.last_updated = datetime.now(timezone.utc)
        batch = existing_batch
    else:
        batch = InventoryBatch(
            facility_id=payload.facility_id,
            medicine_id=payload.medicine_id,
            batch_number=payload.batch_number.strip(),
            available_quantity=payload.quantity,
            reserved_quantity=0,
            expiry_date=payload.expiry_date,
            supplier=payload.supplier.strip(),
            unit_cost=payload.unit_cost,
            last_updated=datetime.now(timezone.utc),
            is_demo=False,
        )
        db.add(batch)

    if (
        not db.query(InventoryPolicy)
        .filter(
            InventoryPolicy.facility_id == payload.facility_id,
            InventoryPolicy.medicine_id == payload.medicine_id,
        )
        .first()
    ):
        db.add(
            InventoryPolicy(
                facility_id=payload.facility_id,
                medicine_id=payload.medicine_id,
                primary_supplier=payload.supplier.strip(),
            )
        )

    db.add(
        ActivityLog(
            event_type="inventory",
            title=f"Incoming Stock Received: {med.name}",
            description=f"+{payload.quantity} {med.unit_of_measurement} (Batch {payload.batch_number}) received at {fac.name}.",
            facility_id=fac.id,
            actor=current_user.username,
            severity="success",
        )
    )
    db.commit()
    db.refresh(batch)
    return batch
