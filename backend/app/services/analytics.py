from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sqlalchemy.orm import Session

from app.models import (
    ConsumptionLog,
    Facility,
    FacilityRoute,
    InventoryBatch,
    InventoryPolicy,
    Medicine,
    PurchaseOrder,
    SystemSetting,
    TransferProposal,
)

RISK_SORT_ORDER = {
    "Critical": 0,
    "High": 1,
    "Moderate": 2,
    "Low": 3,
    "Insufficient Data": 4,
    "No Consumption": 5,
}
PRIORITY_SORT_ORDER = {"Critical": 0, "High": 1, "Moderate": 2, "Low": 3}


def get_or_create_settings(db: Session) -> SystemSetting:
    """Fetch singleton system configuration row, creating defaults if absent."""
    settings = db.get(SystemSetting, 1)
    if not settings:
        settings = SystemSetting(id=1)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def _compute_demand_stats(
    logs: list[ConsumptionLog],
    today: date,
    window_days: int,
    trend_weight: float,
) -> dict[str, Any]:
    """Compute transparent baseline ADC and Scikit-learn OLS trend adjustment."""
    cutoff = today - timedelta(days=window_days - 1)
    window_logs = [l for l in logs if cutoff <= l.consumption_date <= today]
    total_consumed = float(sum(l.quantity_consumed for l in window_logs))
    distinct_days = len({l.consumption_date for l in window_logs})

    if not window_logs:
        return {
            "status": "Insufficient Data",
            "total_consumed": 0.0,
            "baseline_adc": 0.0,
            "effective_adc": 0.0,
            "trend_direction": "Insufficient Data",
            "trend_slope_per_day": 0.0,
            "r2_score": None,
            "data_points": 0,
            "methodology": (
                f"No consumption records found in the last {window_days} days. "
                "Forecast suppressed rather than fabricated."
            ),
        }

    if total_consumed <= 0:
        return {
            "status": "No Consumption",
            "total_consumed": 0.0,
            "baseline_adc": 0.0,
            "effective_adc": 0.0,
            "trend_direction": "Flat (Zero)",
            "trend_slope_per_day": 0.0,
            "r2_score": None,
            "data_points": distinct_days,
            "methodology": (
                f"Zero units consumed over {window_days} days across {distinct_days} logged day(s)."
            ),
        }

    baseline_adc = total_consumed / float(window_days)
    date_index = pd.date_range(start=cutoff, end=today, freq="D")
    daily_series = pd.Series(0.0, index=date_index)
    for l in window_logs:
        ts = pd.Timestamp(l.consumption_date)
        if ts in daily_series.index:
            daily_series[ts] += float(l.quantity_consumed)

    slope = 0.0
    r2_score: float | None = None
    trend_direction = "Stable"
    effective_adc = baseline_adc

    if distinct_days >= 7 and float(daily_series.std()) > 0.0:
        x_vals = np.arange(len(daily_series), dtype=float).reshape(-1, 1)
        y_vals = daily_series.to_numpy(dtype=float)
        model = LinearRegression()
        model.fit(x_vals, y_vals)
        slope = float(model.coef_[0])
        r2_score = round(float(model.score(x_vals, y_vals)), 3)

        end_pred = float(model.predict(np.array([[len(daily_series) - 1 + 3.5]]))[0])
        bounded_pred = max(0.25 * baseline_adc, min(2.0 * baseline_adc, end_pred))
        effective_adc = (1.0 - trend_weight) * baseline_adc + trend_weight * bounded_pred

        rel_slope = (slope * 7.0) / baseline_adc if baseline_adc > 0 else 0.0
        if rel_slope > 0.08:
            trend_direction = "Increasing"
        elif rel_slope < -0.08:
            trend_direction = "Decreasing"

    return {
        "status": "Forecast Active",
        "total_consumed": round(total_consumed, 2),
        "baseline_adc": round(baseline_adc, 3),
        "effective_adc": round(effective_adc, 3),
        "trend_direction": trend_direction,
        "trend_slope_per_day": round(slope, 4),
        "r2_score": r2_score,
        "data_points": distinct_days,
        "methodology": (
            f"Baseline ADC = {total_consumed:.1f} / {window_days}d = {baseline_adc:.2f}/day. "
            + (
                f"OLS LinearRegression trend ({trend_direction}, slope={slope:+.4f}/day, R²={r2_score}) "
                f"blended at {int(trend_weight * 100)}% weight -> {effective_adc:.2f}/day."
                if r2_score is not None
                else "Insufficient variance/days for OLS trend adjustment; using baseline ADC."
            )
        ),
    }


def _aggregate_batch_stock(
    batches: list[InventoryBatch], today: date
) -> dict[str, Any]:
    """Separate active FEFO batches from expired stock and sum stock metrics."""
    non_expired = [b for b in batches if b.expiry_date >= today]
    expired = [b for b in batches if b.expiry_date < today]
    return {
        "non_expired": non_expired,
        "expired": expired,
        "available_stock": sum(b.available_quantity for b in non_expired),
        "reserved_stock": sum(b.reserved_quantity for b in non_expired),
        "usable_stock": sum(
            max(0, b.available_quantity - b.reserved_quantity) for b in non_expired
        ),
        "expired_stock": sum(b.available_quantity for b in expired),
    }


def _classify_stockout_risk(
    usable_stock: int,
    effective_adc: float,
    safety_stock: int,
    min_threshold: int,
    lead_time_days: int,
    confirmed_incoming_lead_time: int,
    demand_status: str,
    today: date,
    settings: SystemSetting,
) -> dict[str, Any]:
    """Evaluate days of inventory, lead-time projection, and risk classifications."""
    if effective_adc > 0:
        days_of_inventory = round(usable_stock / effective_adc, 1)
        est_stockout_date = (
            today + timedelta(days=int(round(days_of_inventory)))
        ).isoformat()
        forecast_lead_demand = round(effective_adc * lead_time_days, 2)
        projected_after_lead = round(
            usable_stock + confirmed_incoming_lead_time - forecast_lead_demand, 2
        )
        below_safety = projected_after_lead < safety_stock

        if usable_stock == 0 or days_of_inventory <= settings.critical_days_threshold:
            risk_level = "Critical"
            rec_action = "Immediate inter-facility transfer & emergency procurement"
        elif days_of_inventory <= settings.high_days_threshold:
            risk_level = "High"
            rec_action = "Initiate priority redistribution transfer or expedited PO"
        elif days_of_inventory <= settings.moderate_days_threshold or below_safety:
            risk_level = "Moderate"
            rec_action = "Schedule replenishment order before lead-time buffer erodes"
        else:
            risk_level = "Low"
            rec_action = "Stock healthy; monitor routine consumption"
    else:
        days_of_inventory = None
        est_stockout_date = None
        forecast_lead_demand = 0.0
        projected_after_lead = float(usable_stock + confirmed_incoming_lead_time)
        below_safety = usable_stock < safety_stock
        risk_level = demand_status
        rec_action = (
            "Verify consumption logging before generating automated forecast"
            if usable_stock > 0
            else "Stock depleted; confirm facility demand before reordering"
        )

    if usable_stock == 0:
        health_status = "Out of Stock"
    elif usable_stock <= safety_stock or risk_level == "Critical":
        health_status = "Critical"
    elif usable_stock < min_threshold or risk_level in ("High", "Moderate"):
        health_status = "Low Stock"
    else:
        health_status = "Healthy"

    return {
        "days_of_inventory": days_of_inventory,
        "estimated_stockout_date": est_stockout_date,
        "forecast_consumption_during_lead_time": forecast_lead_demand,
        "projected_stock_after_lead_time": projected_after_lead,
        "below_safety_after_lead_time": below_safety,
        "shortage_risk": risk_level,
        "health_status": health_status,
        "recommended_action": rec_action,
    }


def _expiry_bucket_label(days_until: int) -> str:
    if days_until <= 7:
        return "0-7 days"
    if days_until <= 15:
        return "8-15 days"
    if days_until <= 30:
        return "16-30 days"
    if days_until <= 60:
        return "31-60 days"
    return ">60 days"


def _compute_fefo_expiry_for_pair(
    fac: Facility,
    med: Medicine,
    stock_info: dict[str, Any],
    effective_adc: float,
    today: date,
    settings: SystemSetting,
) -> tuple[list[dict[str, Any]], float]:
    """Compute FEFO batch expiry exposure without double-counting demand across batches."""
    risks: list[dict[str, Any]] = []
    total_surplus = 0.0

    for eb in stock_info["expired"]:
        if eb.available_quantity <= 0:
            continue
        risks.append(
            {
                "batch_id": eb.id,
                "batch_number": eb.batch_number,
                "facility_id": fac.id,
                "facility_name": fac.name,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "category": med.category,
                "unit_of_measurement": med.unit_of_measurement,
                "available_units": eb.available_quantity,
                "usable_units": 0,
                "expiry_date": eb.expiry_date.isoformat(),
                "days_until_expiry": (eb.expiry_date - today).days,
                "expiry_bucket": "Expired",
                "average_daily_consumption": effective_adc,
                "expected_consumption_before_expiry": 0.0,
                "estimated_units_at_risk": float(eb.available_quantity),
                "estimated_wastage_value": round(eb.available_quantity * eb.unit_cost, 2),
                "risk_severity": "Expired",
                "transfer_eligible": False,
                "suggested_action": "Quarantine & dispose per biomedical protocol (never transfer expired stock)",
            }
        )

    cumulative_demand_consumed = 0.0
    for batch in stock_info["non_expired"]:
        if batch.available_quantity <= 0:
            continue
        b_usable = max(0, batch.available_quantity - batch.reserved_quantity)
        days_until = (batch.expiry_date - today).days

        total_expected_demand = effective_adc * float(max(0, days_until))
        remaining_capacity = max(0.0, total_expected_demand - cumulative_demand_consumed)
        consumed_from_batch = min(float(b_usable), remaining_capacity)
        cumulative_demand_consumed += consumed_from_batch
        expiry_surplus = max(0.0, round(float(b_usable) - consumed_from_batch, 1))
        total_surplus += expiry_surplus

        if expiry_surplus <= 0 and days_until > settings.expiry_alert_days:
            continue

        if days_until <= 7 and expiry_surplus > 0:
            sev = "Critical"
        elif days_until <= 30 and expiry_surplus > 0:
            sev = "High"
        elif days_until <= 60 and expiry_surplus > 0:
            sev = "Moderate"
        else:
            sev = "Low"

        transfer_eligible = days_until > settings.min_arrival_shelf_life_days + 1
        if expiry_surplus <= 0:
            action = "Monitor FEFO dispensing; expected to clear before expiry"
        elif transfer_eligible and days_until <= 45:
            action = "Transfer surplus to a facility with higher demand"
        elif days_until <= 14:
            action = "Prioritize consumption at current facility / flag for authorized review"
        else:
            action = "Review upcoming procurement & prioritize FEFO allocation"

        risks.append(
            {
                "batch_id": batch.id,
                "batch_number": batch.batch_number,
                "facility_id": fac.id,
                "facility_name": fac.name,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "category": med.category,
                "unit_of_measurement": med.unit_of_measurement,
                "available_units": batch.available_quantity,
                "usable_units": b_usable,
                "expiry_date": batch.expiry_date.isoformat(),
                "days_until_expiry": days_until,
                "expiry_bucket": _expiry_bucket_label(days_until),
                "average_daily_consumption": effective_adc,
                "expected_consumption_before_expiry": round(consumed_from_batch, 1),
                "estimated_units_at_risk": expiry_surplus,
                "estimated_wastage_value": round(expiry_surplus * batch.unit_cost, 2),
                "risk_severity": sev,
                "transfer_eligible": transfer_eligible,
                "suggested_action": action,
            }
        )

    return risks, total_surplus


def _compute_procurement_for_pair(
    fac: Facility,
    med: Medicine,
    pred: dict[str, Any],
    today: date,
    settings: SystemSetting,
) -> dict[str, Any] | None:
    """Calculate recommended replenishment order quantity excluding unapproved transfers."""
    adc = pred["average_daily_consumption"]
    lead_time = pred["lead_time_days"]
    safety = pred["safety_stock"]
    usable = pred["usable_stock"]
    confirmed_in = pred["confirmed_incoming_total"]
    days_rem = pred["days_of_inventory"]
    horizon = lead_time + settings.procurement_review_period_days

    if adc > 0:
        forecast_demand = round(adc * horizon, 1)
        target_inventory = round(forecast_demand + safety, 1)
    else:
        forecast_demand = 0.0
        target_inventory = float(pred["min_stock_threshold"])

    order_qty = max(0, math.ceil(target_inventory - usable - confirmed_in))
    if order_qty <= 0:
        return None

    if days_rem is not None and days_rem <= settings.critical_days_threshold:
        prio = "Critical"
    elif days_rem is not None and days_rem <= settings.high_days_threshold:
        prio = "High"
    elif days_rem is not None and days_rem <= settings.moderate_days_threshold:
        prio = "Moderate"
    else:
        prio = "Low"

    proc_date = (
        today
        if days_rem is None
        else today + timedelta(days=max(0, int(days_rem - lead_time - 2)))
    )

    return {
        "facility_id": fac.id,
        "facility_name": fac.name,
        "medicine_id": med.id,
        "medicine_name": med.name,
        "category": med.category,
        "unit_of_measurement": med.unit_of_measurement,
        "current_inventory": usable,
        "confirmed_incoming_supply": confirmed_in,
        "pending_unapproved_transfers": pred["pending_transfer_in"],
        "average_daily_consumption": adc,
        "forecast_demand": forecast_demand,
        "planning_horizon_days": horizon,
        "lead_time_days": lead_time,
        "safety_stock": safety,
        "target_inventory": target_inventory,
        "recommended_order_quantity": order_qty,
        "suggested_procurement_date": proc_date.isoformat(),
        "priority": prio,
        "unit_cost": med.unit_cost,
        "estimated_purchasing_cost": round(order_qty * med.unit_cost, 2),
        "supplier": pred["supplier"],
    }


def _build_redistribution_candidates(
    medicines: dict[int, Medicine],
    facilities: dict[int, Facility],
    pair_lookup: dict[tuple[int, int], dict[str, Any]],
    batches_by_fm: dict[tuple[int, int], list[InventoryBatch]],
    routes: dict[tuple[int, int], FacilityRoute],
    expiry_by_fm_has_surplus: dict[tuple[int, int], float],
    today: date,
    settings: SystemSetting,
    facility_id: int | None,
) -> list[dict[str, Any]]:
    """Match donor surplus facilities to shortage recipients respecting routes and shelf life."""
    recommendations: list[dict[str, Any]] = []
    review_days = settings.procurement_review_period_days

    for mid, med in medicines.items():
        recipients: list[tuple[dict[str, Any], int]] = []
        donors: list[tuple[dict[str, Any], int, list[InventoryBatch]]] = []

        for fid, fac in facilities.items():
            if fac.status != "Active":
                continue
            info = pair_lookup.get((fid, mid))
            if not info:
                continue

            adc = info["average_daily_consumption"]
            usable = info["usable_stock"]
            horizon = info["lead_time_days"] + review_days
            target_need = adc * horizon + info["safety_stock"] if adc > 0 else info["min_stock_threshold"]
            deficit = max(0, math.ceil(target_need - usable - info["confirmed_incoming_total"]))

            is_shortage = (
                info["shortage_risk"] in ("Critical", "High", "Moderate")
                or info["below_safety_after_lead_time"]
                or usable < info["min_stock_threshold"]
            )
            if is_shortage and deficit > 0:
                recipients.append((info, deficit))

            donor_reserve = math.ceil(target_need)
            surplus = max(0, usable - donor_reserve)
            if surplus > 0 and info["shortage_risk"] not in ("Critical", "High"):
                eligible_batches = [
                    b
                    for b in batches_by_fm.get((fid, mid), [])
                    if b.expiry_date >= today
                    and (b.available_quantity - b.reserved_quantity) > 0
                ]
                if eligible_batches:
                    donors.append((info, surplus, eligible_batches))

        for rec_info, deficit in recipients:
            rfid = rec_info["facility_id"]
            for don_info, donor_surplus, don_batches in donors:
                dfid = don_info["facility_id"]
                if dfid == rfid:
                    continue
                if facility_id is not None and rfid != facility_id and dfid != facility_id:
                    continue

                route = routes.get((dfid, rfid))
                distance_km = route.distance_km if route else 35.0
                transit_hours = route.transit_hours if route else 2.5
                max_units = route.max_transfer_units if route else 500
                cold_ok = route.cold_chain_supported if route else True
                transport_mode = route.transport_mode if route else "Regional Courier"

                if med.requires_cold_chain and not cold_ok:
                    continue

                transit_days = math.ceil(transit_hours / 24.0)
                valid_batch = next(
                    (
                        b
                        for b in don_batches
                        if (b.expiry_date - today).days - transit_days
                        >= settings.min_arrival_shelf_life_days
                    ),
                    None,
                )
                if not valid_batch:
                    continue

                batch_usable = max(0, valid_batch.available_quantity - valid_batch.reserved_quantity)
                recommended_qty = min(donor_surplus, deficit, max_units, batch_usable)
                if recommended_qty <= 0:
                    continue

                rec_days = rec_info["days_of_inventory"]
                urgency_score = max(0.0, 20.0 - rec_days) * 3.0 if rec_days is not None else 10.0
                exp_surplus = expiry_by_fm_has_surplus.get((dfid, mid), 0.0)
                score = round(
                    urgency_score
                    + (30.0 if exp_surplus > 0 else 0.0)
                    + (recommended_qty / max(1, deficit)) * 20.0
                    - distance_km * 0.15,
                    1,
                )

                days_to_exp = (valid_batch.expiry_date - today).days
                new_rec_days = (
                    round(
                        (rec_info["usable_stock"] + recommended_qty)
                        / rec_info["average_daily_consumption"],
                        1,
                    )
                    if rec_info["average_daily_consumption"] > 0
                    else None
                )

                reason = (
                    f"{rec_info['facility_name']} faces {rec_info['shortage_risk']} shortage risk"
                    + (
                        f" (est. stockout in {rec_days} days at {rec_info['average_daily_consumption']}/day)"
                        if rec_days is not None
                        else ""
                    )
                    + f". {don_info['facility_name']} holds {donor_surplus} surplus units above its own safety & lead-time reserve."
                    + (
                        f" Batch {valid_batch.batch_number} expires in {days_to_exp} days ({exp_surplus:.0f} units at expiry risk), allowing FEFO rescue."
                        if exp_surplus > 0
                        else ""
                    )
                )
                impact = (
                    f"Extends {rec_info['facility_name']} runway"
                    + (
                        f" from {rec_days}d to {new_rec_days}d"
                        if rec_days is not None and new_rec_days is not None
                        else ""
                    )
                    + f". Saves up to ${recommended_qty * med.unit_cost:,.2f} in potential wastage/emergency sourcing."
                )

                recommendations.append(
                    {
                        "recommendation_key": f"RED-{mid}-{dfid}-{rfid}-{valid_batch.id}",
                        "medicine_id": mid,
                        "medicine_name": med.name,
                        "category": med.category,
                        "unit_of_measurement": med.unit_of_measurement,
                        "unit_cost": med.unit_cost,
                        "source_facility_id": dfid,
                        "source_facility_name": don_info["facility_name"],
                        "source_facility_code": don_info["facility_code"],
                        "destination_facility_id": rfid,
                        "destination_facility_name": rec_info["facility_name"],
                        "destination_facility_code": rec_info["facility_code"],
                        "source_batch_id": valid_batch.id,
                        "source_batch_number": valid_batch.batch_number,
                        "batch_expiry_date": valid_batch.expiry_date.isoformat(),
                        "days_until_batch_expiry": days_to_exp,
                        "remaining_shelf_life_on_arrival_days": days_to_exp - transit_days,
                        "source_usable_stock": don_info["usable_stock"],
                        "available_donor_surplus": donor_surplus,
                        "recipient_usable_stock": rec_info["usable_stock"],
                        "recipient_predicted_shortage": deficit,
                        "recipient_days_remaining": rec_days,
                        "recipient_risk": rec_info["shortage_risk"],
                        "recommended_transfer_quantity": recommended_qty,
                        "distance_km": distance_km,
                        "estimated_transit_hours": transit_hours,
                        "transport_mode": transport_mode,
                        "expiry_units_rescued": min(recommended_qty, round(exp_surplus)),
                        "score": score,
                        "reason": reason,
                        "expected_impact": impact,
                    }
                )

    recommendations.sort(key=lambda x: x["score"], reverse=True)
    return recommendations


def compute_supply_intelligence(
    db: Session,
    facility_id: int | None = None,
    window_days_override: int | None = None,
) -> dict[str, Any]:
    """
    Execute the end-to-end deterministic + ML-assisted supply intelligence pipeline:
    stockout predictions, FEFO expiry intelligence, redistribution matching, and procurement.
    """
    today = date.today()
    settings = get_or_create_settings(db)
    window_days = window_days_override or settings.forecast_window_days

    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    policies = {(p.facility_id, p.medicine_id): p for p in db.query(InventoryPolicy).all()}
    batches_all = db.query(InventoryBatch).order_by(InventoryBatch.expiry_date.asc()).all()
    routes = {(r.from_facility_id, r.to_facility_id): r for r in db.query(FacilityRoute).all()}

    cutoff_logs = today - timedelta(days=max(window_days, 90))
    logs_all = (
        db.query(ConsumptionLog)
        .filter(ConsumptionLog.consumption_date >= cutoff_logs)
        .all()
    )

    batches_by_fm: dict[tuple[int, int], list[InventoryBatch]] = defaultdict(list)
    for b in batches_all:
        batches_by_fm[(b.facility_id, b.medicine_id)].append(b)

    logs_by_fm: dict[tuple[int, int], list[ConsumptionLog]] = defaultdict(list)
    for l in logs_all:
        logs_by_fm[(l.facility_id, l.medicine_id)].append(l)

    confirmed_po_by_fm: dict[tuple[int, int], list[PurchaseOrder]] = defaultdict(list)
    for po in db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(("Approved", "Ordered"))).all():
        confirmed_po_by_fm[(po.facility_id, po.medicine_id)].append(po)

    confirmed_in_transfers: dict[tuple[int, int], int] = defaultdict(int)
    pending_in_transfers: dict[tuple[int, int], int] = defaultdict(int)
    for tr in db.query(TransferProposal).all():
        if tr.status in ("Approved", "In Transit"):
            confirmed_in_transfers[(tr.destination_facility_id, tr.medicine_id)] += tr.quantity
        elif tr.status in ("Suggested", "Pending Approval"):
            pending_in_transfers[(tr.destination_facility_id, tr.medicine_id)] += tr.quantity

    pair_keys = set(policies.keys()) | set(batches_by_fm.keys()) | set(logs_by_fm.keys())
    predictions: list[dict[str, Any]] = []
    expiry_risks: list[dict[str, Any]] = []
    procurement_plans: list[dict[str, Any]] = []
    pair_lookup: dict[tuple[int, int], dict[str, Any]] = {}
    expiry_surplus_by_fm: dict[tuple[int, int], float] = defaultdict(float)

    for fid, mid in sorted(pair_keys):
        fac = facilities.get(fid)
        med = medicines.get(mid)
        if not fac or not med:
            continue

        pol = policies.get((fid, mid))
        min_t = pol.min_stock_threshold if pol else 20
        safety = pol.safety_stock if pol else 10
        lead = pol.lead_time_days if pol else 5
        supplier = pol.primary_supplier if pol else "MedSource Pharma"

        stock_info = _aggregate_batch_stock(batches_by_fm.get((fid, mid), []), today)
        demand_stats = _compute_demand_stats(
            logs_by_fm.get((fid, mid), []),
            today,
            window_days,
            settings.trend_adjustment_weight,
        )
        pos = confirmed_po_by_fm.get((fid, mid), [])
        conf_lead = sum(
            po.quantity
            for po in pos
            if po.expected_delivery_date <= today + timedelta(days=lead)
        ) + confirmed_in_transfers.get((fid, mid), 0)
        conf_total = sum(po.quantity for po in pos) + confirmed_in_transfers.get((fid, mid), 0)

        risk_info = _classify_stockout_risk(
            stock_info["usable_stock"],
            demand_stats["effective_adc"],
            safety,
            min_t,
            lead,
            conf_lead,
            demand_stats["status"],
            today,
            settings,
        )

        pred_record = {
            "facility_id": fid,
            "facility_name": fac.name,
            "facility_code": fac.code,
            "medicine_id": mid,
            "medicine_code": med.medicine_code,
            "medicine_name": med.name,
            "generic_name": med.generic_name,
            "category": med.category,
            "unit_of_measurement": med.unit_of_measurement,
            "unit_cost": med.unit_cost,
            "available_stock": stock_info["available_stock"],
            "reserved_stock": stock_info["reserved_stock"],
            "usable_stock": stock_info["usable_stock"],
            "expired_stock": stock_info["expired_stock"],
            "min_stock_threshold": min_t,
            "safety_stock": safety,
            "lead_time_days": lead,
            "supplier": supplier,
            "confirmed_incoming_lead_time": conf_lead,
            "confirmed_incoming_total": conf_total,
            "pending_transfer_in": pending_in_transfers.get((fid, mid), 0),
            "baseline_adc": demand_stats["baseline_adc"],
            "average_daily_consumption": demand_stats["effective_adc"],
            "total_window_consumption": demand_stats["total_consumed"],
            "window_days": window_days,
            "trend_direction": demand_stats["trend_direction"],
            "trend_slope_per_day": demand_stats["trend_slope_per_day"],
            "r2_score": demand_stats["r2_score"],
            "data_points": demand_stats["data_points"],
            "forecast_status": demand_stats["status"],
            "methodology": demand_stats["methodology"],
            "predicted_days_remaining": risk_info["days_of_inventory"],
            **risk_info,
        }
        pair_lookup[(fid, mid)] = pred_record

        pair_expiry, pair_surplus = _compute_fefo_expiry_for_pair(
            fac, med, stock_info, demand_stats["effective_adc"], today, settings
        )
        if pair_surplus > 0:
            expiry_surplus_by_fm[(fid, mid)] = pair_surplus

        if facility_id is None or fid == facility_id:
            predictions.append(pred_record)
            expiry_risks.extend(pair_expiry)
            plan = _compute_procurement_for_pair(fac, med, pred_record, today, settings)
            if plan:
                procurement_plans.append(plan)

    redistribution_recommendations = _build_redistribution_candidates(
        medicines,
        facilities,
        pair_lookup,
        batches_by_fm,
        routes,
        expiry_surplus_by_fm,
        today,
        settings,
        facility_id,
    )

    predictions.sort(
        key=lambda x: (
            RISK_SORT_ORDER.get(x["shortage_risk"], 6),
            x["days_of_inventory"] if x["days_of_inventory"] is not None else 9999,
        )
    )
    expiry_risks.sort(key=lambda x: x["days_until_expiry"])
    procurement_plans.sort(
        key=lambda x: (
            PRIORITY_SORT_ORDER.get(x["priority"], 4),
            -x["estimated_purchasing_cost"],
        )
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "forecast_window_days": window_days,
            "critical_days_threshold": settings.critical_days_threshold,
            "high_days_threshold": settings.high_days_threshold,
            "moderate_days_threshold": settings.moderate_days_threshold,
            "expiry_alert_days": settings.expiry_alert_days,
            "min_arrival_shelf_life_days": settings.min_arrival_shelf_life_days,
            "procurement_review_period_days": settings.procurement_review_period_days,
            "trend_adjustment_weight": settings.trend_adjustment_weight,
        },
        "predictions": predictions,
        "expiry_risks": expiry_risks,
        "redistribution_recommendations": redistribution_recommendations,
        "procurement_plans": procurement_plans,
    }


def compute_depletion_series(
    prediction: dict[str, Any], horizon_days: int = 21
) -> list[dict[str, Any]]:
    """Build day-by-day projected stock depletion curve for visual forecasting."""
    today = date.today()
    adc = prediction["average_daily_consumption"]
    stock = float(prediction["usable_stock"])
    safety = float(prediction["safety_stock"])
    incoming = float(prediction["confirmed_incoming_lead_time"])
    lead = int(prediction["lead_time_days"])

    return [
        {
            "day": f"Day {d}",
            "date": (today + timedelta(days=d)).isoformat(),
            "projected_stock": max(0.0, round(stock - adc * d, 1)),
            "projected_with_incoming": max(
                0.0, round(stock + (incoming if d >= lead else 0.0) - adc * d, 1)
            ),
            "safety_stock": safety,
        }
        for d in range(horizon_days + 1)
    ]
