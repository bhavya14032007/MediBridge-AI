from collections import defaultdict
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ActivityLog,
    ConsumptionLog,
    Facility,
    FacilityRoute,
    Medicine,
    PurchaseOrder,
    TransferProposal,
    User,
)
from app.schemas import FacilityCreate, FacilityUpdate
from app.security import (
    ROLE_SYSTEM_ADMIN,
    ensure_facility_scope,
    get_current_user,
    require_roles,
)
from app.services.analytics import compute_supply_intelligence

router = APIRouter(prefix="/api/facilities", tags=["Healthcare Facilities"])


@router.get("")
def list_facilities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    facilities = db.query(Facility).order_by(Facility.id.asc()).all()
    intel = compute_supply_intelligence(db)
    fac_summary: dict[int, dict] = {
        f.id: {
            "total_units": 0,
            "unique_medicines": 0,
            "critical_count": 0,
            "expiry_risk_units": 0.0,
            "surplus_opportunities": 0,
        }
        for f in facilities
    }

    for p in intel["predictions"]:
        s = fac_summary.get(p["facility_id"])
        if not s:
            continue
        s["total_units"] += p["available_stock"]
        s["unique_medicines"] += 1
        if p["shortage_risk"] in ("Critical", "High"):
            s["critical_count"] += 1

    for e in intel["expiry_risks"]:
        s = fac_summary.get(e["facility_id"])
        if s and e["estimated_units_at_risk"] > 0:
            s["expiry_risk_units"] += e["estimated_units_at_risk"]

    for r in intel["redistribution_recommendations"]:
        s = fac_summary.get(r["source_facility_id"])
        if s:
            s["surplus_opportunities"] += 1

    return [
        {
            "id": f.id,
            "code": f.code,
            "name": f.name,
            "facility_type": f.facility_type,
            "address": f.address,
            "city": f.city,
            "state": f.state,
            "contact_name": f.contact_name,
            "contact_phone": f.contact_phone,
            "contact_email": f.contact_email,
            "storage_capacity_units": f.storage_capacity_units,
            "status": f.status,
            "supported_categories": f.supported_categories,
            "is_demo": f.is_demo,
            **fac_summary[f.id],
        }
        for f in facilities
    ]


@router.get("/routes")
def list_routes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    facilities = {f.id: f for f in db.query(Facility).all()}
    routes = db.query(FacilityRoute).all()
    return [
        {
            "id": r.id,
            "from_facility_id": r.from_facility_id,
            "from_facility_name": facilities[r.from_facility_id].name,
            "from_code": facilities[r.from_facility_id].code,
            "to_facility_id": r.to_facility_id,
            "to_facility_name": facilities[r.to_facility_id].name,
            "to_code": facilities[r.to_facility_id].code,
            "distance_km": r.distance_km,
            "transit_hours": r.transit_hours,
            "cold_chain_supported": r.cold_chain_supported,
            "max_transfer_units": r.max_transfer_units,
            "transport_mode": r.transport_mode,
        }
        for r in routes
        if r.from_facility_id in facilities and r.to_facility_id in facilities
    ]


@router.get("/{facility_id}")
def get_facility_detail(
    facility_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_facility_scope(current_user, facility_id)
    fac = db.get(Facility, facility_id)
    if not fac:
        raise HTTPException(status_code=404, detail="Facility not found.")

    intel = compute_supply_intelligence(db, facility_id=facility_id)
    meds = {m.id: m for m in db.query(Medicine).all()}
    facs = {f.id: f for f in db.query(Facility).all()}

    critical_stock = [
        p for p in intel["predictions"] if p["shortage_risk"] in ("Critical", "High", "Moderate")
    ]
    surplus_medicines = [
        r for r in intel["redistribution_recommendations"] if r["source_facility_id"] == facility_id
    ]
    expiry_risks = [e for e in intel["expiry_risks"] if e["estimated_units_at_risk"] > 0]

    # 30-day consumption trend
    today = date.today()
    cutoff = today - timedelta(days=29)
    logs = (
        db.query(ConsumptionLog)
        .filter(
            ConsumptionLog.facility_id == facility_id,
            ConsumptionLog.consumption_date >= cutoff,
        )
        .all()
    )
    daily: dict[date, float] = defaultdict(float)
    for l in logs:
        daily[l.consumption_date] += l.quantity_consumed
    consumption_trends = [
        {
            "date": (cutoff + timedelta(days=i)).isoformat(),
            "label": (cutoff + timedelta(days=i)).strftime("%b %d"),
            "units": round(daily[cutoff + timedelta(days=i)], 1),
        }
        for i in range(30)
    ]

    incoming_transfers = [
        {
            "id": tr.id,
            "transfer_code": tr.transfer_code,
            "medicine_name": meds[tr.medicine_id].name if tr.medicine_id in meds else "Medicine",
            "counterparty": facs[tr.source_facility_id].name if tr.source_facility_id in facs else "Facility",
            "quantity": tr.quantity,
            "status": tr.status,
            "created_at": tr.created_at.isoformat(),
        }
        for tr in db.query(TransferProposal)
        .filter(TransferProposal.destination_facility_id == facility_id)
        .order_by(TransferProposal.created_at.desc())
        .all()
    ]

    outgoing_transfers = [
        {
            "id": tr.id,
            "transfer_code": tr.transfer_code,
            "medicine_name": meds[tr.medicine_id].name if tr.medicine_id in meds else "Medicine",
            "counterparty": facs[tr.destination_facility_id].name if tr.destination_facility_id in facs else "Facility",
            "quantity": tr.quantity,
            "status": tr.status,
            "created_at": tr.created_at.isoformat(),
        }
        for tr in db.query(TransferProposal)
        .filter(TransferProposal.source_facility_id == facility_id)
        .order_by(TransferProposal.created_at.desc())
        .all()
    ]

    procurement_activity = [
        {
            "id": po.id,
            "po_number": po.po_number,
            "medicine_name": meds[po.medicine_id].name if po.medicine_id in meds else "Medicine",
            "quantity": po.quantity,
            "supplier": po.supplier,
            "status": po.status,
            "expected_delivery_date": po.expected_delivery_date.isoformat(),
        }
        for po in db.query(PurchaseOrder)
        .filter(PurchaseOrder.facility_id == facility_id)
        .order_by(PurchaseOrder.created_at.desc())
        .all()
    ]

    return {
        "facility": {
            "id": fac.id,
            "code": fac.code,
            "name": fac.name,
            "facility_type": fac.facility_type,
            "address": fac.address,
            "city": fac.city,
            "state": fac.state,
            "contact_name": fac.contact_name,
            "contact_phone": fac.contact_phone,
            "contact_email": fac.contact_email,
            "storage_capacity_units": fac.storage_capacity_units,
            "status": fac.status,
            "supported_categories": fac.supported_categories,
            "is_demo": fac.is_demo,
        },
        "inventory_overview": intel["predictions"],
        "critical_stock": critical_stock,
        "surplus_medicines": surplus_medicines,
        "expiry_risks": expiry_risks,
        "consumption_trends": consumption_trends,
        "incoming_transfers": incoming_transfers,
        "outgoing_transfers": outgoing_transfers,
        "procurement_activity": procurement_activity,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_facility(
    payload: FacilityCreate,
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.query(Facility).filter(Facility.code == payload.code.strip()).first():
        raise HTTPException(status_code=409, detail="Facility code already exists.")

    fac = Facility(
        code=payload.code.strip(),
        name=payload.name.strip(),
        facility_type=payload.facility_type.strip(),
        address=payload.address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        contact_name=payload.contact_name.strip(),
        contact_phone=payload.contact_phone.strip(),
        contact_email=payload.contact_email.strip(),
        storage_capacity_units=payload.storage_capacity_units,
        status=payload.status,
        supported_categories=payload.supported_categories,
        is_demo=False,
    )
    db.add(fac)
    db.flush()

    # Connect default logistics routes to existing facilities
    existing = db.query(Facility).filter(Facility.id != fac.id).all()
    for other in existing:
        db.add(
            FacilityRoute(
                from_facility_id=fac.id,
                to_facility_id=other.id,
                distance_km=65.0,
                transit_hours=2.5,
                cold_chain_supported=True,
                max_transfer_units=400,
            )
        )
        db.add(
            FacilityRoute(
                from_facility_id=other.id,
                to_facility_id=fac.id,
                distance_km=65.0,
                transit_hours=2.5,
                cold_chain_supported=True,
                max_transfer_units=400,
            )
        )

    db.add(
        ActivityLog(
            event_type="facility",
            title=f"Facility Added: {fac.name}",
            description=f"{fac.facility_type} in {fac.city}, {fac.state} registered by {current_user.username}.",
            facility_id=fac.id,
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(fac)
    return fac


@router.patch("/{facility_id}")
def update_facility(
    facility_id: int,
    payload: FacilityUpdate,
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    fac = db.get(Facility, facility_id)
    if not fac:
        raise HTTPException(status_code=404, detail="Facility not found.")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(fac, field, val)
    db.commit()
    db.refresh(fac)
    return fac
