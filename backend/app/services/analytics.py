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


def get_or_create_settings(db: Session) -> SystemSetting:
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
    """Compute transparent baseline ADC and Scikit-learn linear trend adjustment."""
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

    # Build dense daily series with Pandas for LinearRegression trend detection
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
        X = np.arange(len(daily_series), dtype=float).reshape(-1, 1)
        y = daily_series.to_numpy(dtype=float)
        model = LinearRegression()
        model.fit(X, y)
        slope = float(model.coef_[0])
        r2_score = round(float(model.score(X, y)), 3)

        # Project 7 days ahead from end of window using fitted line, bounded safely
        end_pred = float(model.predict(np.array([[len(daily_series) - 1 + 3.5]]))[0])
        bounded_pred = max(0.25 * baseline_adc, min(2.0 * baseline_adc, end_pred))
        effective_adc = (1.0 - trend_weight) * baseline_adc + trend_weight * bounded_pred

        rel_slope = (slope * 7.0) / baseline_adc if baseline_adc > 0 else 0.0
        if rel_slope > 0.08:
            trend_direction = "Increasing"
        elif rel_slope < -0.08:
            trend_direction = "Decreasing"
        else:
            trend_direction = "Stable"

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


def compute_supply_intelligence(
    db: Session,
    facility_id: int | None = None,
    window_days_override: int | None = None,
) -> dict[str, Any]:
    """
    Execute the complete deterministic + ML-assisted supply intelligence pipeline:
    1. FEFO batch aggregation
    2. Stockout predictions
    3. Batch-level FEFO expiry intelligence
    4. Cross-facility smart redistribution matching & ranking
    5. Intelligent procurement planning
    """
    today = date.today()
    settings = get_or_create_settings(db)
    window_days = window_days_override or settings.forecast_window_days

    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    policies = {
        (p.facility_id, p.medicine_id): p for p in db.query(InventoryPolicy).all()
    }
    batches_all = db.query(InventoryBatch).order_by(InventoryBatch.expiry_date.asc()).all()
    routes = {
        (r.from_facility_id, r.to_facility_id): r for r in db.query(FacilityRoute).all()
    }
    purchase_orders = db.query(PurchaseOrder).all()
    transfers = db.query(TransferProposal).all()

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
    for po in purchase_orders:
        if po.status in ("Approved", "Ordered"):
            confirmed_po_by_fm[(po.facility_id, po.medicine_id)].append(po)

    confirmed_in_transfers_by_fm: dict[tuple[int, int], int] = defaultdict(int)
    pending_in_transfers_by_fm: dict[tuple[int, int], int] = defaultdict(int)
    for tr in transfers:
        if tr.status in ("Approved", "In Transit"):
            confirmed_in_transfers_by_fm[(tr.destination_facility_id, tr.medicine_id)] += tr.quantity
        elif tr.status in ("Suggested", "Pending Approval"):
            pending_in_transfers_by_fm[(tr.destination_facility_id, tr.medicine_id)] += tr.quantity

    pair_keys = set(policies.keys()) | set(batches_by_fm.keys()) | set(logs_by_fm.keys())

    predictions: list[dict[str, Any]] = []
    expiry_risks: list[dict[str, Any]] = []
    procurement_plans: list[dict[str, Any]] = []

    pair_lookup: dict[tuple[int, int], dict[str, Any]] = {}
    expiry_by_fm_has_surplus: dict[tuple[int, int], float] = defaultdict(float)

    for fid, mid in sorted(pair_keys):
        fac = facilities.get(fid)
        med = medicines.get(mid)
        if not fac or not med:
            continue

        pol = policies.get((fid, mid))
        min_threshold = pol.min_stock_threshold if pol else 20
        safety_stock = pol.safety_stock if pol else 10
        lead_time_days = pol.lead_time_days if pol else 5
        supplier = pol.primary_supplier if pol else "MedSource Pharma"

        fm_batches = batches_by_fm.get((fid, mid), [])
        non_expired_batches = [b for b in fm_batches if b.expiry_date >= today]
        expired_batches = [b for b in fm_batches if b.expiry_date < today]

        available_stock = sum(b.available_quantity for b in non_expired_batches)
        reserved_stock = sum(b.reserved_quantity for b in non_expired_batches)
        usable_stock = sum(
            max(0, b.available_quantity - b.reserved_quantity)
            for b in non_expired_batches
        )
        expired_stock = sum(b.available_quantity for b in expired_batches)

        demand_stats = _compute_demand_stats(
            logs_by_fm.get((fid, mid), []),
            today,
            window_days,
            settings.trend_adjustment_weight,
        )
        effective_adc = demand_stats["effective_adc"]

        pos = confirmed_po_by_fm.get((fid, mid), [])
        confirmed_incoming_lead_time = sum(
            po.quantity
            for po in pos
            if po.expected_delivery_date <= today + timedelta(days=lead_time_days)
        ) + confirmed_in_transfers_by_fm.get((fid, mid), 0)

        confirmed_incoming_total = sum(po.quantity for po in pos) + confirmed_in_transfers_by_fm.get(
            (fid, mid), 0
        )

        # Stockout calculation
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
            risk_level = demand_stats["status"]  # "Insufficient Data" or "No Consumption"
            rec_action = (
                "Verify consumption logging before generating automated forecast"
                if usable_stock > 0
                else "Stock depleted; confirm facility demand before reordering"
            )

        # Health status classification for inventory overview
        if usable_stock == 0:
            health_status = "Out of Stock"
        elif usable_stock <= safety_stock or risk_level == "Critical":
            health_status = "Critical"
        elif usable_stock < min_threshold or risk_level in ("High", "Moderate"):
            health_status = "Low Stock"
        else:
            health_status = "Healthy"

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
            "available_stock": available_stock,
            "reserved_stock": reserved_stock,
            "usable_stock": usable_stock,
            "expired_stock": expired_stock,
            "min_stock_threshold": min_threshold,
            "safety_stock": safety_stock,
            "lead_time_days": lead_time_days,
            "supplier": supplier,
            "confirmed_incoming_lead_time": confirmed_incoming_lead_time,
            "confirmed_incoming_total": confirmed_incoming_total,
            "pending_transfer_in": pending_in_transfers_by_fm.get((fid, mid), 0),
            "baseline_adc": demand_stats["baseline_adc"],
            "average_daily_consumption": effective_adc,
            "total_window_consumption": demand_stats["total_consumed"],
            "window_days": window_days,
            "trend_direction": demand_stats["trend_direction"],
            "trend_slope_per_day": demand_stats["trend_slope_per_day"],
            "r2_score": demand_stats["r2_score"],
            "data_points": demand_stats["data_points"],
            "forecast_status": demand_stats["status"],
            "methodology": demand_stats["methodology"],
            "days_of_inventory": days_of_inventory,
            "predicted_days_remaining": days_of_inventory,
            "estimated_stockout_date": est_stockout_date,
            "forecast_consumption_during_lead_time": forecast_lead_demand,
            "projected_stock_after_lead_time": projected_after_lead,
            "below_safety_after_lead_time": below_safety,
            "shortage_risk": risk_level,
            "health_status": health_status,
            "recommended_action": rec_action,
        }
        pair_lookup[(fid, mid)] = pred_record
        if facility_id is None or fid == facility_id:
            predictions.append(pred_record)

        # FEFO Batch Expiry Intelligence (without double-counting demand)
        for eb in expired_batches:
            if eb.available_quantity > 0:
                days_past = (eb.expiry_date - today).days
                rec = {
                    "batch_id": eb.id,
                    "batch_number": eb.batch_number,
                    "facility_id": fid,
                    "facility_name": fac.name,
                    "medicine_id": mid,
                    "medicine_name": med.name,
                    "category": med.category,
                    "unit_of_measurement": med.unit_of_measurement,
                    "available_units": eb.available_quantity,
                    "usable_units": 0,
                    "expiry_date": eb.expiry_date.isoformat(),
                    "days_until_expiry": days_past,
                    "expiry_bucket": "Expired",
                    "average_daily_consumption": effective_adc,
                    "expected_consumption_before_expiry": 0.0,
                    "estimated_units_at_risk": float(eb.available_quantity),
                    "estimated_wastage_value": round(eb.available_quantity * eb.unit_cost, 2),
                    "risk_severity": "Expired",
                    "transfer_eligible": False,
                    "suggested_action": "Quarantine & dispose per biomedical protocol (never transfer expired stock)",
                }
                if facility_id is None or fid == facility_id:
                    expiry_risks.append(rec)

        cumulative_demand_consumed = 0.0
        for batch in non_expired_batches:
            b_usable = max(0, batch.available_quantity - batch.reserved_quantity)
            if batch.available_quantity <= 0:
                continue
            days_until = (batch.expiry_date - today).days

            if days_until <= 7:
                bucket = "0-7 days"
            elif days_until <= 15:
                bucket = "8-15 days"
            elif days_until <= 30:
                bucket = "16-30 days"
            elif days_until <= 60:
                bucket = "31-60 days"
            else:
                bucket = ">60 days"

            total_expected_demand = effective_adc * float(max(0, days_until))
            remaining_demand_capacity = max(
                0.0, total_expected_demand - cumulative_demand_consumed
            )
            consumed_from_this_batch = min(float(b_usable), remaining_demand_capacity)
            cumulative_demand_consumed += consumed_from_this_batch
            expiry_surplus = max(0.0, round(float(b_usable) - consumed_from_this_batch, 1))

            if expiry_surplus > 0:
                expiry_by_fm_has_surplus[(fid, mid)] += expiry_surplus

            if expiry_surplus > 0 or days_until <= settings.expiry_alert_days:
                if days_until <= 7 and expiry_surplus > 0:
                    sev = "Critical"
                elif days_until <= 30 and expiry_surplus > 0:
                    sev = "High"
                elif days_until <= 60 and expiry_surplus > 0:
                    sev = "Moderate"
                else:
                    sev = "Low"

                # Determine safe shelf-life eligibility
                transfer_eligible = days_until > settings.min_arrival_shelf_life_days + 1
                if expiry_surplus <= 0:
                    action = "Monitor FEFO dispensing; expected to clear before expiry"
                elif transfer_eligible and days_until <= 45:
                    action = "Transfer surplus to a facility with higher demand"
                elif days_until <= 14:
                    action = "Prioritize consumption at current facility / flag for authorized review"
                else:
                    action = "Review upcoming procurement & prioritize FEFO allocation"

                rec = {
                    "batch_id": batch.id,
                    "batch_number": batch.batch_number,
                    "facility_id": fid,
                    "facility_name": fac.name,
                    "medicine_id": mid,
                    "medicine_name": med.name,
                    "category": med.category,
                    "unit_of_measurement": med.unit_of_measurement,
                    "available_units": batch.available_quantity,
                    "usable_units": b_usable,
                    "expiry_date": batch.expiry_date.isoformat(),
                    "days_until_expiry": days_until,
                    "expiry_bucket": bucket,
                    "average_daily_consumption": effective_adc,
                    "expected_consumption_before_expiry": round(consumed_from_this_batch, 1),
                    "estimated_units_at_risk": expiry_surplus,
                    "estimated_wastage_value": round(expiry_surplus * batch.unit_cost, 2),
                    "risk_severity": sev,
                    "transfer_eligible": transfer_eligible,
                    "suggested_action": action,
                }
                if facility_id is None or fid == facility_id:
                    expiry_risks.append(rec)

        # Procurement Planning
        horizon = lead_time_days + settings.procurement_review_period_days
        if effective_adc > 0:
            forecast_demand_horizon = round(effective_adc * horizon, 1)
            target_inventory = round(forecast_demand_horizon + safety_stock, 1)
        else:
            forecast_demand_horizon = 0.0
            target_inventory = float(min_threshold)

        rec_order_qty = max(
            0, math.ceil(target_inventory - usable_stock - confirmed_incoming_total)
        )
        if rec_order_qty > 0:
            if days_of_inventory is not None and days_of_inventory <= settings.critical_days_threshold:
                prio = "Critical"
            elif days_of_inventory is not None and days_of_inventory <= settings.high_days_threshold:
                prio = "High"
            elif days_of_inventory is not None and days_of_inventory <= settings.moderate_days_threshold:
                prio = "Moderate"
            else:
                prio = "Low"

            if days_of_inventory is None:
                proc_date = today
            else:
                days_until_order = max(0, int(days_of_inventory - lead_time_days - 2))
                proc_date = today + timedelta(days=days_until_order)

            plan = {
                "facility_id": fid,
                "facility_name": fac.name,
                "medicine_id": mid,
                "medicine_name": med.name,
                "category": med.category,
                "unit_of_measurement": med.unit_of_measurement,
                "current_inventory": usable_stock,
                "confirmed_incoming_supply": confirmed_incoming_total,
                "pending_unapproved_transfers": pending_in_transfers_by_fm.get((fid, mid), 0),
                "average_daily_consumption": effective_adc,
                "forecast_demand": forecast_demand_horizon,
                "planning_horizon_days": horizon,
                "lead_time_days": lead_time_days,
                "safety_stock": safety_stock,
                "target_inventory": target_inventory,
                "recommended_order_quantity": rec_order_qty,
                "suggested_procurement_date": proc_date.isoformat(),
                "priority": prio,
                "unit_cost": med.unit_cost,
                "estimated_purchasing_cost": round(rec_order_qty * med.unit_cost, 2),
                "supplier": supplier,
            }
            if facility_id is None or fid == facility_id:
                procurement_plans.append(plan)

    # Smart Resource Redistribution Engine (evaluated globally across all facilities)
    redistribution_recommendations: list[dict[str, Any]] = []
    review_days = settings.procurement_review_period_days

    for mid, med in medicines.items():
        # Step 1 & 2: Identify recipients with predicted shortage or below safety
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
            safety = info["safety_stock"]
            lead = info["lead_time_days"]
            confirmed_in = info["confirmed_incoming_total"]
            days_rem = info["days_of_inventory"]

            target_need = adc * (lead + review_days) + safety if adc > 0 else info["min_stock_threshold"]
            deficit = max(0, math.ceil(target_need - usable - confirmed_in))

            is_shortage = (
                info["shortage_risk"] in ("Critical", "High", "Moderate")
                or info["below_safety_after_lead_time"]
                or usable < info["min_stock_threshold"]
            )
            if is_shortage and deficit > 0:
                recipients.append((info, deficit))

            # Step 3 & 4: Donors with genuine surplus beyond their own lead + review + safety stock
            donor_reserve = math.ceil((adc * (lead + review_days) + safety) if adc > 0 else info["min_stock_threshold"])
            surplus = max(0, usable - donor_reserve)
            if surplus > 0 and info["shortage_risk"] not in ("Critical", "High"):
                eligible_batches = [
                    b
                    for b in batches_by_fm.get((fid, mid), [])
                    if b.expiry_date >= today and (b.available_quantity - b.reserved_quantity) > 0
                ]
                if eligible_batches:
                    donors.append((info, surplus, eligible_batches))

        # Step 5 & 6: Evaluate routes, shelf life, constraints, and rank pairs
        candidates: list[dict[str, Any]] = []
        for rec_info, deficit in recipients:
            rfid = rec_info["facility_id"]
            if facility_id is not None and rfid != facility_id and all(
                d[0]["facility_id"] != facility_id for d in donors
            ):
                continue

            for don_info, donor_surplus, don_batches in donors:
                dfid = don_info["facility_id"]
                if dfid == rfid:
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

                # FEFO batch selection respecting min_arrival_shelf_life_days
                valid_batch = None
                valid_batch_usable = 0
                for b in don_batches:
                    days_to_exp = (b.expiry_date - today).days
                    remaining_on_arrival = days_to_exp - transit_days
                    if remaining_on_arrival >= settings.min_arrival_shelf_life_days:
                        valid_batch = b
                        valid_batch_usable = max(0, b.available_quantity - b.reserved_quantity)
                        break

                if not valid_batch:
                    continue

                recommended_qty = min(
                    donor_surplus, deficit, max_units, valid_batch_usable
                )
                if recommended_qty <= 0:
                    continue

                rec_days = rec_info["days_of_inventory"]
                urgency_score = (
                    max(0.0, 20.0 - rec_days) * 3.0 if rec_days is not None else 10.0
                )
                exp_surplus_units = expiry_by_fm_has_surplus.get((dfid, mid), 0.0)
                expiry_rescue_bonus = 30.0 if exp_surplus_units > 0 else 0.0
                distance_penalty = distance_km * 0.15
                coverage_bonus = (recommended_qty / max(1, deficit)) * 20.0
                score = round(
                    urgency_score + expiry_rescue_bonus + coverage_bonus - distance_penalty,
                    1,
                )

                days_to_exp = (valid_batch.expiry_date - today).days
                new_rec_days = (
                    round((rec_info["usable_stock"] + recommended_qty) / rec_info["average_daily_consumption"], 1)
                    if rec_info["average_daily_consumption"] > 0
                    else None
                )

                reason_parts = [
                    f"{rec_info['facility_name']} faces {rec_info['shortage_risk']} shortage risk"
                    + (
                        f" (est. stockout in {rec_days} days at {rec_info['average_daily_consumption']}/day)"
                        if rec_days is not None
                        else ""
                    )
                    + ".",
                    f"{don_info['facility_name']} holds {donor_surplus} surplus units above its own safety & lead-time reserve.",
                ]
                if exp_surplus_units > 0:
                    reason_parts.append(
                        f"Batch {valid_batch.batch_number} expires in {days_to_exp} days ({exp_surplus_units:.0f} units at expiry risk), allowing FEFO rescue."
                    )

                impact_parts = [
                    f"Extends {rec_info['facility_name']} runway"
                    + (f" from {rec_days}d to {new_rec_days}d" if rec_days is not None and new_rec_days is not None else "")
                    + ".",
                    f"Saves up to ${recommended_qty * med.unit_cost:,.2f} in potential wastage/emergency sourcing.",
                ]

                candidates.append(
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
                        "expiry_units_rescued": min(recommended_qty, round(exp_surplus_units)),
                        "score": score,
                        "reason": " ".join(reason_parts),
                        "expected_impact": " ".join(impact_parts),
                    }
                )

        # Keep ranked candidates (filtered by facility_id if requested)
        candidates.sort(key=lambda x: x["score"], reverse=True)
        for c in candidates:
            if facility_id is None or (
                c["source_facility_id"] == facility_id
                or c["destination_facility_id"] == facility_id
            ):
                redistribution_recommendations.append(c)

    redistribution_recommendations.sort(key=lambda x: x["score"], reverse=True)
    predictions.sort(
        key=lambda x: (
            {"Critical": 0, "High": 1, "Moderate": 2, "Low": 3, "Insufficient Data": 4, "No Consumption": 5}.get(
                x["shortage_risk"], 6
            ),
            x["days_of_inventory"] if x["days_of_inventory"] is not None else 9999,
        )
    )
    expiry_risks.sort(key=lambda x: x["days_until_expiry"])
    procurement_plans.sort(
        key=lambda x: (
            {"Critical": 0, "High": 1, "Moderate": 2, "Low": 3}.get(x["priority"], 4),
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

    series = []
    for d in range(horizon_days + 1):
        day_date = today + timedelta(days=d)
        baseline_proj = max(0.0, round(stock - adc * d, 1))
        with_supply_proj = max(
            0.0,
            round(stock + (incoming if d >= lead else 0.0) - adc * d, 1),
        )
        series.append(
            {
                "day": f"Day {d}",
                "date": day_date.isoformat(),
                "projected_stock": baseline_proj,
                "projected_with_incoming": with_supply_proj,
                "safety_stock": safety,
            }
        )
    return series
