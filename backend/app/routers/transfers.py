import math
import uuid
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ActivityLog,
    Facility,
    FacilityRoute,
    InventoryBatch,
    Medicine,
    TransferProposal,
    User,
)
from app.schemas import (
    TransferActionRequest,
    TransferProposalCreate,
    TransferQuantityAdjust,
)
from app.security import (
    ROLE_FACILITY_ADMIN,
    ROLE_INVENTORY_OPERATOR,
    ROLE_SUPPLY_MANAGER,
    ROLE_SYSTEM_ADMIN,
    get_current_user,
    require_roles,
    resolve_scoped_facility_id,
)
from app.services.analytics import compute_supply_intelligence, get_or_create_settings

router = APIRouter(prefix="/api/transfers", tags=["Smart Resource Redistribution"])


@router.get("/recommendations")
def get_redistribution_recommendations(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = resolve_scoped_facility_id(current_user, facility_id)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)
    return {
        "recommendations": intel["redistribution_recommendations"],
        "settings": intel["settings"],
    }


@router.get("")
def list_transfers(
    status_filter: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TransferProposal).order_by(TransferProposal.created_at.desc())
    if (
        current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
    ):
        fid = current_user.facility_id
        q = q.filter(
            (TransferProposal.source_facility_id == fid)
            | (TransferProposal.destination_facility_id == fid)
        )
    if status_filter and status_filter != "All":
        q = q.filter(TransferProposal.status == status_filter)

    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    batches = {b.id: b for b in db.query(InventoryBatch).all()}

    results = []
    for tr in q.all():
        med = medicines.get(tr.medicine_id)
        src = facilities.get(tr.source_facility_id)
        dst = facilities.get(tr.destination_facility_id)
        batch = batches.get(tr.source_batch_id) if tr.source_batch_id else None
        results.append(
            {
                "id": tr.id,
                "transfer_code": tr.transfer_code,
                "medicine_id": tr.medicine_id,
                "medicine_name": med.name if med else "Unknown",
                "unit_of_measurement": med.unit_of_measurement if med else "units",
                "source_facility_id": tr.source_facility_id,
                "source_facility_name": src.name if src else "Unknown",
                "destination_facility_id": tr.destination_facility_id,
                "destination_facility_name": dst.name if dst else "Unknown",
                "source_batch_id": tr.source_batch_id,
                "source_batch_number": batch.batch_number if batch else None,
                "batch_expiry_date": batch.expiry_date.isoformat() if batch else None,
                "quantity": tr.quantity,
                "status": tr.status,
                "estimated_transit_hours": tr.estimated_transit_hours,
                "reason": tr.reason,
                "expected_impact": tr.expected_impact,
                "requested_by": tr.requested_by,
                "approved_by": tr.approved_by,
                "created_at": tr.created_at.isoformat(),
                "updated_at": tr.updated_at.isoformat(),
            }
        )
    return results


@router.post("", status_code=status.HTTP_201_CREATED)
def create_transfer_proposal(
    payload: TransferProposalCreate,
    current_user: User = Depends(
        require_roles(
            ROLE_SYSTEM_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_FACILITY_ADMIN,
            ROLE_INVENTORY_OPERATOR,
        )
    ),
    db: Session = Depends(get_db),
):
    """Create a transfer proposal in 'Pending Approval' status without modifying stock yet."""
    if (
        current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id is not None
        and current_user.facility_id
        not in (payload.source_facility_id, payload.destination_facility_id)
    ):
        raise HTTPException(
            status_code=403,
            detail="You may only propose transfers involving your assigned facility.",
        )

    med = db.get(Medicine, payload.medicine_id)
    src = db.get(Facility, payload.source_facility_id)
    dst = db.get(Facility, payload.destination_facility_id)
    if not med or not src or not dst:
        raise HTTPException(status_code=404, detail="Medicine or facility not found.")

    route = (
        db.query(FacilityRoute)
        .filter(
            FacilityRoute.from_facility_id == src.id,
            FacilityRoute.to_facility_id == dst.id,
        )
        .first()
    )
    transit_hours = route.transit_hours if route else 2.5
    max_units = route.max_transfer_units if route else 500
    if med.requires_cold_chain and route and not route.cold_chain_supported:
        raise HTTPException(
            status_code=400,
            detail=f"{med.name} requires cold-chain transport, which is unavailable on route {src.code} -> {dst.code}.",
        )
    if payload.quantity > max_units:
        raise HTTPException(
            status_code=400,
            detail=f"Requested quantity ({payload.quantity}) exceeds route transport capacity ({max_units} units).",
        )

    today = date.today()
    settings = get_or_create_settings(db)
    transit_days = math.ceil(transit_hours / 24.0)

    if payload.source_batch_id:
        batch = db.get(InventoryBatch, payload.source_batch_id)
        if (
            not batch
            or batch.facility_id != src.id
            or batch.medicine_id != med.id
        ):
            raise HTTPException(status_code=404, detail="Selected source batch not found.")
        usable = max(0, batch.available_quantity - batch.reserved_quantity)
        days_left = (batch.expiry_date - today).days
        if days_left < 0:
            raise HTTPException(status_code=400, detail="Cannot propose transfer of an expired batch.")
        if days_left - transit_days < settings.min_arrival_shelf_life_days:
            raise HTTPException(
                status_code=400,
                detail=f"Batch {batch.batch_number} will have insufficient shelf life on arrival ({days_left - transit_days}d < {settings.min_arrival_shelf_life_days}d policy).",
            )
        if payload.quantity > usable:
            raise HTTPException(
                status_code=400,
                detail=f"Quantity ({payload.quantity}) exceeds batch usable stock ({usable}).",
            )
    else:
        batches = (
            db.query(InventoryBatch)
            .filter(
                InventoryBatch.facility_id == src.id,
                InventoryBatch.medicine_id == med.id,
                InventoryBatch.expiry_date >= today,
            )
            .order_by(InventoryBatch.expiry_date.asc())
            .all()
        )
        eligible = [
            b
            for b in batches
            if (b.expiry_date - today).days - transit_days >= settings.min_arrival_shelf_life_days
            and (b.available_quantity - b.reserved_quantity) > 0
        ]
        total_eligible = sum(b.available_quantity - b.reserved_quantity for b in eligible)
        if payload.quantity > total_eligible:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient shelf-life-compliant usable stock at {src.name} ({total_eligible} eligible units).",
            )

    code = f"TRF-{today.strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"
    proposal = TransferProposal(
        transfer_code=code,
        medicine_id=med.id,
        source_facility_id=src.id,
        destination_facility_id=dst.id,
        source_batch_id=payload.source_batch_id,
        quantity=payload.quantity,
        status="Pending Approval",
        estimated_transit_hours=transit_hours,
        reason=payload.reason or f"Redistribution proposal from {src.name} to {dst.name}",
        expected_impact=f"Transfers {payload.quantity} {med.unit_of_measurement} to mitigate shortage at {dst.name}.",
        requested_by=current_user.username,
    )
    db.add(proposal)
    db.add(
        ActivityLog(
            event_type="transfer",
            title=f"Transfer Proposed: {code}",
            description=f"{payload.quantity} {med.unit_of_measurement} of {med.name} proposed ({src.name} -> {dst.name}) by {current_user.username}. Pending approval.",
            facility_id=dst.id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(proposal)
    return proposal


def _ensure_transfer_scope(user: User, tr: TransferProposal) -> None:
    """Enforce facility scope on transfer proposal modifications."""
    if (
        user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and user.facility_id is not None
        and user.facility_id not in (tr.source_facility_id, tr.destination_facility_id)
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied for transfer proposals outside your assigned facility.",
        )


@router.patch("/{transfer_id}")
def adjust_transfer_proposal(
    transfer_id: int,
    payload: TransferQuantityAdjust,
    current_user: User = Depends(
        require_roles(ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER, ROLE_FACILITY_ADMIN)
    ),
    db: Session = Depends(get_db),
):
    tr = db.get(TransferProposal, transfer_id)
    if not tr:
        raise HTTPException(status_code=404, detail="Transfer proposal not found.")
    _ensure_transfer_scope(current_user, tr)
    if tr.status not in ("Suggested", "Pending Approval"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit transfer quantity in status '{tr.status}'.",
        )
    tr.quantity = payload.quantity
    if payload.reason is not None:
        tr.reason = payload.reason
    tr.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tr)
    return tr


@router.post("/{transfer_id}/action")
def transition_transfer_status(
    transfer_id: int,
    payload: TransferActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TransferProposal, transfer_id)
    if not tr:
        raise HTTPException(status_code=404, detail="Transfer proposal not found.")
    _ensure_transfer_scope(current_user, tr)

    med = db.get(Medicine, tr.medicine_id)
    src = db.get(Facility, tr.source_facility_id)
    dst = db.get(Facility, tr.destination_facility_id)
    today = date.today()
    now = datetime.now(timezone.utc)
    action = payload.action

    if action == "approve":
        if current_user.role not in (ROLE_SYSTEM_ADMIN, ROLE_SUPPLY_MANAGER):
            raise HTTPException(
                status_code=403,
                detail="Only System Administrators or Supply Chain Managers may approve transfers.",
            )
        if tr.status not in ("Suggested", "Pending Approval"):
            raise HTTPException(
                status_code=400, detail=f"Cannot approve transfer in status '{tr.status}'."
            )
        # Verify stock availability before approval
        batches = (
            db.query(InventoryBatch)
            .filter(
                InventoryBatch.facility_id == tr.source_facility_id,
                InventoryBatch.medicine_id == tr.medicine_id,
                InventoryBatch.expiry_date >= today,
            )
            .order_by(InventoryBatch.expiry_date.asc())
            .all()
        )
        usable = sum(max(0, b.available_quantity - b.reserved_quantity) for b in batches)
        if tr.quantity > usable:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient usable stock at source facility ({usable} available vs {tr.quantity} requested).",
            )
        tr.status = "Approved"
        tr.approved_by = current_user.username
        tr.updated_at = now
        sev = "success"

    elif action == "reject":
        if current_user.role not in (
            ROLE_SYSTEM_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_FACILITY_ADMIN,
        ):
            raise HTTPException(status_code=403, detail="Not authorized to reject transfers.")
        if tr.status not in ("Suggested", "Pending Approval"):
            raise HTTPException(
                status_code=400, detail=f"Cannot reject transfer in status '{tr.status}'."
            )
        tr.status = "Rejected"
        tr.approved_by = current_user.username
        tr.updated_at = now
        sev = "warning"

    elif action == "dispatch":
        if current_user.role not in (
            ROLE_SYSTEM_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_FACILITY_ADMIN,
        ):
            raise HTTPException(status_code=403, detail="Not authorized to dispatch transfers.")
        if tr.status != "Approved":
            raise HTTPException(
                status_code=400, detail="Only 'Approved' transfers can move to 'In Transit'."
            )
        tr.status = "In Transit"
        tr.updated_at = now
        sev = "info"

    elif action == "complete":
        if current_user.role not in (
            ROLE_SYSTEM_ADMIN,
            ROLE_SUPPLY_MANAGER,
            ROLE_FACILITY_ADMIN,
        ):
            raise HTTPException(status_code=403, detail="Not authorized to complete transfers.")
        if tr.status not in ("Approved", "In Transit"):
            raise HTTPException(
                status_code=400,
                detail="Transfer must be 'Approved' or 'In Transit' before completion.",
            )

        # Deduct from source batch(es) using FEFO (prioritizing specified source_batch_id if valid)
        batches = (
            db.query(InventoryBatch)
            .filter(
                InventoryBatch.facility_id == tr.source_facility_id,
                InventoryBatch.medicine_id == tr.medicine_id,
                InventoryBatch.expiry_date >= today,
            )
            .order_by(InventoryBatch.expiry_date.asc())
            .all()
        )
        if tr.source_batch_id:
            batches.sort(key=lambda b: (0 if b.id == tr.source_batch_id else 1, b.expiry_date))

        total_usable = sum(max(0, b.available_quantity - b.reserved_quantity) for b in batches)
        if tr.quantity > total_usable:
            raise HTTPException(
                status_code=400,
                detail=f"Source facility stock changed; only {total_usable} usable units remain.",
            )

        remaining = tr.quantity
        transferred_expiry = today
        transferred_supplier = "Inter-Facility Transfer"
        transferred_cost = med.unit_cost if med else 10.0
        for b in batches:
            usable = max(0, b.available_quantity - b.reserved_quantity)
            if usable <= 0:
                continue
            take = min(usable, remaining)
            b.available_quantity -= take
            b.last_updated = now
            transferred_expiry = b.expiry_date
            transferred_supplier = f"Transfer from {src.code if src else 'Facility'}"
            transferred_cost = b.unit_cost
            remaining -= take
            if remaining == 0:
                break

        # Add received batch at destination facility
        dest_batch = InventoryBatch(
            facility_id=tr.destination_facility_id,
            medicine_id=tr.medicine_id,
            batch_number=f"{tr.transfer_code}-RCV",
            available_quantity=tr.quantity,
            reserved_quantity=0,
            expiry_date=transferred_expiry,
            supplier=transferred_supplier,
            unit_cost=transferred_cost,
            last_updated=now,
            is_demo=False,
        )
        db.add(dest_batch)
        tr.status = "Completed"
        tr.updated_at = now
        sev = "success"

    elif action == "cancel":
        if tr.status in ("Completed", "Rejected", "Cancelled"):
            raise HTTPException(
                status_code=400, detail=f"Cannot cancel transfer in status '{tr.status}'."
            )
        tr.status = "Cancelled"
        tr.updated_at = now
        sev = "warning"

    db.add(
        ActivityLog(
            event_type="transfer",
            title=f"Transfer {tr.transfer_code}: {tr.status}",
            description=(
                f"{tr.quantity} {med.unit_of_measurement if med else 'units'} of "
                f"{med.name if med else 'Medicine'} ({src.name if src else ''} -> {dst.name if dst else ''}) "
                f"marked {tr.status} by {current_user.username}."
                + (f" Note: {payload.notes}" if payload.notes else "")
            ),
            facility_id=tr.destination_facility_id,
            actor=current_user.username,
            severity=sev,
        )
    )
    db.commit()
    db.refresh(tr)
    return tr
