import csv
import io
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR, get_current_user
from app.services.analytics import compute_depletion_series, compute_supply_intelligence

router = APIRouter(prefix="/api/analytics", tags=["Predictions, Expiry & Reports"])


def _scope_facility(user: User, facility_id: int | None) -> int | None:
    if user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR) and user.facility_id:
        return user.facility_id
    return facility_id


@router.get("/stockouts")
def get_stockout_predictions(
    facility_id: int | None = Query(default=None),
    window_days: int | None = Query(default=None, ge=7, le=90),
    risk_level: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = _scope_facility(current_user, facility_id)
    intel = compute_supply_intelligence(
        db, facility_id=eff_fac, window_days_override=window_days
    )
    preds = intel["predictions"]
    if risk_level and risk_level != "All":
        preds = [p for p in preds if p["shortage_risk"] == risk_level]

    return {
        "settings": intel["settings"],
        "predictions": preds,
    }


@router.get("/stockouts/depletion/{facility_id}/{medicine_id}")
def get_depletion_curve(
    facility_id: int,
    medicine_id: int,
    horizon_days: int = Query(default=21, ge=7, le=60),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    intel = compute_supply_intelligence(db, facility_id=facility_id)
    match = next(
        (
            p
            for p in intel["predictions"]
            if p["facility_id"] == facility_id and p["medicine_id"] == medicine_id
        ),
        None,
    )
    if not match:
        return {"prediction": None, "series": []}
    return {
        "prediction": match,
        "series": compute_depletion_series(match, horizon_days=horizon_days),
    }


@router.get("/expiry")
def get_expiry_intelligence(
    facility_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = _scope_facility(current_user, facility_id)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)
    risks = intel["expiry_risks"]
    if severity and severity != "All":
        risks = [r for r in risks if r["risk_severity"] == severity]
    return {
        "settings": intel["settings"],
        "total_units_at_risk": round(
            sum(r["estimated_units_at_risk"] for r in risks), 1
        ),
        "total_wastage_value": round(
            sum(r["estimated_wastage_value"] for r in risks), 2
        ),
        "expiry_risks": risks,
    }


@router.get("/reports/summary")
def get_reports_summary(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = _scope_facility(current_user, facility_id)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)

    by_category: dict[str, dict] = {}
    for p in intel["predictions"]:
        cat = p["category"]
        if cat not in by_category:
            by_category[cat] = {
                "category": cat,
                "total_units": 0,
                "inventory_value": 0.0,
                "shortage_items": 0,
            }
        by_category[cat]["total_units"] += p["available_stock"]
        by_category[cat]["inventory_value"] = round(
            by_category[cat]["inventory_value"] + p["available_stock"] * p["unit_cost"],
            2,
        )
        if p["shortage_risk"] in ("Critical", "High"):
            by_category[cat]["shortage_items"] += 1

    expiry_by_category: dict[str, float] = {}
    for e in intel["expiry_risks"]:
        cat = e["category"]
        expiry_by_category[cat] = round(
            expiry_by_category.get(cat, 0.0) + e["estimated_wastage_value"], 2
        )

    for cat, item in by_category.items():
        item["wastage_risk_value"] = expiry_by_category.get(cat, 0.0)

    total_redistribution_value = round(
        sum(
            r["recommended_transfer_quantity"] * r["unit_cost"]
            for r in intel["redistribution_recommendations"]
        ),
        2,
    )
    total_procurement_cost = round(
        sum(pr["estimated_purchasing_cost"] for pr in intel["procurement_plans"]), 2
    )

    return {
        "generated_at": intel["generated_at"],
        "category_breakdown": list(by_category.values()),
        "metrics": {
            "total_predictions": len(intel["predictions"]),
            "critical_or_high_shortages": sum(
                1
                for p in intel["predictions"]
                if p["shortage_risk"] in ("Critical", "High")
            ),
            "at_risk_expiry_batches": sum(
                1 for e in intel["expiry_risks"] if e["estimated_units_at_risk"] > 0
            ),
            "total_wastage_risk_value": round(
                sum(e["estimated_wastage_value"] for e in intel["expiry_risks"]), 2
            ),
            "potential_redistribution_savings": total_redistribution_value,
            "recommended_procurement_spend": total_procurement_cost,
        },
        "predictions": intel["predictions"],
        "expiry_risks": intel["expiry_risks"],
        "redistribution_recommendations": intel["redistribution_recommendations"],
        "procurement_plans": intel["procurement_plans"],
    }


@router.get("/reports/export/{report_type}")
def export_report_csv(
    report_type: str,
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = _scope_facility(current_user, facility_id)
    intel = compute_supply_intelligence(db, facility_id=eff_fac)

    buf = io.StringIO()
    writer = csv.writer(buf)

    if report_type == "stockouts":
        writer.writerow(
            [
                "Facility",
                "Medicine",
                "Usable Stock",
                "ADC",
                "Days Remaining",
                "Est Stockout Date",
                "Lead Time (d)",
                "Shortage Risk",
                "Recommended Action",
            ]
        )
        for p in intel["predictions"]:
            writer.writerow(
                [
                    p["facility_name"],
                    p["medicine_name"],
                    p["usable_stock"],
                    p["average_daily_consumption"],
                    p["days_of_inventory"] if p["days_of_inventory"] is not None else "N/A",
                    p["estimated_stockout_date"] or "N/A",
                    p["lead_time_days"],
                    p["shortage_risk"],
                    p["recommended_action"],
                ]
            )
    elif report_type == "expiry":
        writer.writerow(
            [
                "Facility",
                "Medicine",
                "Batch Number",
                "Available Units",
                "Expiry Date",
                "Days Until Expiry",
                "Estimated Units at Risk",
                "Wastage Value ($)",
                "Suggested Action",
            ]
        )
        for e in intel["expiry_risks"]:
            writer.writerow(
                [
                    e["facility_name"],
                    e["medicine_name"],
                    e["batch_number"],
                    e["available_units"],
                    e["expiry_date"],
                    e["days_until_expiry"],
                    e["estimated_units_at_risk"],
                    e["estimated_wastage_value"],
                    e["suggested_action"],
                ]
            )
    elif report_type == "procurement":
        writer.writerow(
            [
                "Facility",
                "Medicine",
                "Current Inventory",
                "Forecast Demand",
                "Safety Stock",
                "Confirmed Incoming",
                "Recommended Order Qty",
                "Suggested Date",
                "Priority",
                "Est Cost ($)",
                "Supplier",
            ]
        )
        for pr in intel["procurement_plans"]:
            writer.writerow(
                [
                    pr["facility_name"],
                    pr["medicine_name"],
                    pr["current_inventory"],
                    pr["forecast_demand"],
                    pr["safety_stock"],
                    pr["confirmed_incoming_supply"],
                    pr["recommended_order_quantity"],
                    pr["suggested_procurement_date"],
                    pr["priority"],
                    pr["estimated_purchasing_cost"],
                    pr["supplier"],
                ]
            )
    else:
        writer.writerow(
            [
                "Medicine",
                "Source Facility",
                "Destination Facility",
                "Batch",
                "Batch Expiry",
                "Donor Surplus",
                "Recipient Deficit",
                "Recommended Qty",
                "Transit Hours",
                "Reason",
            ]
        )
        for r in intel["redistribution_recommendations"]:
            writer.writerow(
                [
                    r["medicine_name"],
                    r["source_facility_name"],
                    r["destination_facility_name"],
                    r["source_batch_number"],
                    r["batch_expiry_date"],
                    r["available_donor_surplus"],
                    r["recipient_predicted_shortage"],
                    r["recommended_transfer_quantity"],
                    r["estimated_transit_hours"],
                    r["reason"],
                ]
            )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="medibridge_{report_type}_report.csv"'
        },
    )
