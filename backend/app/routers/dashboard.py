from collections import defaultdict
from datetime import date, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ActivityLog,
    ConsumptionLog,
    Facility,
    InventoryBatch,
    Medicine,
    TransferProposal,
    User,
)
from app.security import get_current_user, resolve_scoped_facility_id
from app.services.analytics import compute_depletion_series, compute_supply_intelligence

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard & Search"])


@router.get("/overview")
def get_overview(
    facility_id: int | None = Query(default=None),
    trend_days: int = Query(default=30, ge=7, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    forecast_medicine_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = resolve_scoped_facility_id(current_user, facility_id)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)
    today = date.today()

    facilities = db.query(Facility).all()
    if eff_fac is not None:
        scoped_facilities = [f for f in facilities if f.id == eff_fac]
    else:
        scoped_facilities = facilities

    preds = intel["predictions"]
    expiry_risks = intel["expiry_risks"]
    reds = intel["redistribution_recommendations"]

    total_facilities = len(scoped_facilities)
    unique_medicines = len({p["medicine_id"] for p in preds})
    total_available_units = sum(p["available_stock"] for p in preds)
    critical_stock_count = sum(
        1 for p in preds if p["health_status"] in ("Critical", "Out of Stock")
    )
    shortages_within_7_days = sum(
        1
        for p in preds
        if p["shortage_risk"] in ("Critical", "High")
        or (p["days_of_inventory"] is not None and p["days_of_inventory"] <= 7)
    )
    approaching_expiry_batches = sum(
        1
        for e in expiry_risks
        if 0 <= e["days_until_expiry"] <= 30 and e["available_units"] > 0
    )
    redistribution_opportunities = len(reds)
    estimated_wastage_risk = round(
        sum(e["estimated_wastage_value"] for e in expiry_risks if e["estimated_units_at_risk"] > 0),
        2,
    )

    # A. Inventory Health distribution
    health_counts = defaultdict(int)
    for p in preds:
        health_counts[p["health_status"]] += 1
    inventory_health = [
        {"status": "Healthy", "count": health_counts["Healthy"], "color": "#0d9488"},
        {"status": "Low Stock", "count": health_counts["Low Stock"], "color": "#d97706"},
        {"status": "Critical", "count": health_counts["Critical"], "color": "#dc2626"},
        {"status": "Out of Stock", "count": health_counts["Out of Stock"], "color": "#64748b"},
    ]

    # B. Consumption Trends (custom date range or last 7, 30, or 90 days)
    range_end = end_date if end_date and end_date <= today else today
    range_start = (
        start_date
        if start_date and start_date <= range_end
        else range_end - timedelta(days=trend_days - 1)
    )
    span_days = min(180, max(1, (range_end - range_start).days + 1))
    range_start = range_end - timedelta(days=span_days - 1)

    logs_query = db.query(ConsumptionLog).filter(
        ConsumptionLog.consumption_date >= range_start,
        ConsumptionLog.consumption_date <= range_end,
    )
    if eff_fac is not None:
        logs_query = logs_query.filter(ConsumptionLog.facility_id == eff_fac)
    daily_totals: dict[date, float] = defaultdict(float)
    for l in logs_query.all():
        daily_totals[l.consumption_date] += l.quantity_consumed

    consumption_trends = []
    for i in range(span_days):
        d = range_start + timedelta(days=i)
        consumption_trends.append(
            {"date": d.isoformat(), "label": d.strftime("%b %d"), "units": round(daily_totals[d], 1)}
        )

    # C. Shortage Forecast Depletion for selected medicine (defaults to highest-risk medicine)
    selected_pred = None
    if forecast_medicine_id:
        matches = [p for p in preds if p["medicine_id"] == forecast_medicine_id]
        if matches:
            selected_pred = matches[0]
    if not selected_pred:
        active_preds = [p for p in preds if p["average_daily_consumption"] > 0]
        selected_pred = active_preds[0] if active_preds else (preds[0] if preds else None)

    shortage_forecast = {
        "selected": selected_pred,
        "series": compute_depletion_series(selected_pred, 21) if selected_pred else [],
    }

    # D. Expiry Overview across all batches grouped by windows
    batches_q = db.query(InventoryBatch)
    if eff_fac is not None:
        batches_q = batches_q.filter(InventoryBatch.facility_id == eff_fac)
    bucket_totals = {
        "0-7 days": {"batches": 0, "units": 0},
        "8-15 days": {"batches": 0, "units": 0},
        "16-30 days": {"batches": 0, "units": 0},
        "31-60 days": {"batches": 0, "units": 0},
        "More than 60 days": {"batches": 0, "units": 0},
    }
    for b in batches_q.all():
        if b.available_quantity <= 0:
            continue
        days_left = (b.expiry_date - today).days
        if days_left < 0:
            continue
        if days_left <= 7:
            k = "0-7 days"
        elif days_left <= 15:
            k = "8-15 days"
        elif days_left <= 30:
            k = "16-30 days"
        elif days_left <= 60:
            k = "31-60 days"
        else:
            k = "More than 60 days"
        bucket_totals[k]["batches"] += 1
        bucket_totals[k]["units"] += b.available_quantity

    expiry_overview = [
        {"window": w, "batches": vals["batches"], "units": vals["units"]}
        for w, vals in bucket_totals.items()
    ]

    # E. Facility Comparison
    global_intel = intel if eff_fac is None else compute_supply_intelligence(db, facility_id=None)
    fac_stats: dict[int, dict] = {}
    for f in facilities:
        fac_stats[f.id] = {
            "facility_id": f.id,
            "code": f.code,
            "name": f.name.split("—")[0].strip(),
            "full_name": f.name,
            "healthy": 0,
            "low_stock": 0,
            "critical": 0,
            "shortage_risks": 0,
            "total_units": 0,
        }
    for p in global_intel["predictions"]:
        st = fac_stats.get(p["facility_id"])
        if not st:
            continue
        st["total_units"] += p["available_stock"]
        if p["health_status"] == "Healthy":
            st["healthy"] += 1
        elif p["health_status"] == "Low Stock":
            st["low_stock"] += 1
        else:
            st["critical"] += 1
        if p["shortage_risk"] in ("Critical", "High"):
            st["shortage_risks"] += 1

    # F. Recent Activity
    act_q = db.query(ActivityLog).order_by(ActivityLog.created_at.desc())
    if eff_fac is not None:
        act_q = act_q.filter(
            (ActivityLog.facility_id == eff_fac) | (ActivityLog.facility_id.is_(None))
        )
    recent_activity = [
        {
            "id": a.id,
            "event_type": a.event_type,
            "title": a.title,
            "description": a.description,
            "actor": a.actor,
            "severity": a.severity,
            "created_at": a.created_at.isoformat(),
        }
        for a in act_q.limit(12).all()
    ]

    return {
        "kpis": {
            "total_facilities": total_facilities,
            "unique_medicines": unique_medicines,
            "total_available_units": total_available_units,
            "critical_stock_count": critical_stock_count,
            "shortages_within_7_days": shortages_within_7_days,
            "approaching_expiry_batches": approaching_expiry_batches,
            "redistribution_opportunities": redistribution_opportunities,
            "estimated_wastage_risk": estimated_wastage_risk,
        },
        "inventory_health": inventory_health,
        "consumption_trends": consumption_trends,
        "shortage_forecast": shortage_forecast,
        "expiry_overview": expiry_overview,
        "facility_comparison": list(fac_stats.values()),
        "recent_activity": recent_activity,
        "medicines_list": [
            {"id": m.id, "name": m.name, "code": m.medicine_code}
            for m in db.query(Medicine).order_by(Medicine.name).all()
        ],
    }


@router.get("/notifications")
def get_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = resolve_scoped_facility_id(current_user, None)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)
    notifications = []

    for p in intel["predictions"]:
        if p["shortage_risk"] in ("Critical", "High"):
            notifications.append(
                {
                    "id": f"notif-stk-{p['facility_id']}-{p['medicine_id']}",
                    "type": "shortage",
                    "severity": p["shortage_risk"].lower(),
                    "title": f"{p['shortage_risk']} Shortage: {p['medicine_name']}",
                    "message": f"{p['facility_name']} has {p['usable_stock']} units (~{p['days_of_inventory']}d left).",
                    "target_page": "predictions",
                }
            )

    for e in intel["expiry_risks"][:5]:
        if e["estimated_units_at_risk"] > 0 and e["days_until_expiry"] <= 30:
            notifications.append(
                {
                    "id": f"notif-exp-{e['batch_id']}",
                    "type": "expiry",
                    "severity": "warning",
                    "title": f"Expiry Alert: {e['medicine_name']}",
                    "message": f"Batch {e['batch_number']} ({e['estimated_units_at_risk']:.0f} units at risk) expires in {e['days_until_expiry']}d at {e['facility_name']}.",
                    "target_page": "expiry",
                }
            )

    pending_tr = db.query(TransferProposal).filter(TransferProposal.status == "Pending Approval").all()
    for tr in pending_tr:
        notifications.append(
            {
                "id": f"notif-tr-{tr.id}",
                "type": "transfer",
                "severity": "info",
                "title": f"Transfer Pending Approval: {tr.transfer_code}",
                "message": f"{tr.quantity} units awaiting authorization.",
                "target_page": "redistribution",
            }
        )

    return {"count": len(notifications), "items": notifications[:15]}


@router.get("/search")
def global_search(
    q: str = Query(min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    medicines = (
        db.query(Medicine)
        .filter(
            (Medicine.name.ilike(term))
            | (Medicine.generic_name.ilike(term))
            | (Medicine.medicine_code.ilike(term))
            | (Medicine.category.ilike(term))
        )
        .limit(8)
        .all()
    )
    facilities = (
        db.query(Facility)
        .filter(
            (Facility.name.ilike(term))
            | (Facility.code.ilike(term))
            | (Facility.city.ilike(term))
        )
        .limit(6)
        .all()
    )
    batches = (
        db.query(InventoryBatch)
        .filter(InventoryBatch.batch_number.ilike(term))
        .limit(6)
        .all()
    )
    return {
        "medicines": [
            {"id": m.id, "code": m.medicine_code, "name": m.name, "category": m.category}
            for m in medicines
        ],
        "facilities": [
            {"id": f.id, "code": f.code, "name": f.name, "city": f.city}
            for f in facilities
        ],
        "batches": [
            {
                "id": b.id,
                "batch_number": b.batch_number,
                "facility_id": b.facility_id,
                "medicine_id": b.medicine_id,
                "available_quantity": b.available_quantity,
            }
            for b in batches
        ],
    }
