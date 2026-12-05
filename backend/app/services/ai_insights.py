from __future__ import annotations

import json
import urllib.request
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Facility, Medicine
from app.services.analytics import compute_supply_intelligence


def generate_structured_insights(
    db: Session,
    facility_id: int | None = None,
) -> list[dict[str, Any]]:
    """
    Generate deterministic, grounded, explainable AI insights across
    stockout risk, expiry intelligence, smart redistribution, and procurement.
    """
    intel = compute_supply_intelligence(db, facility_id=facility_id)
    insights: list[dict[str, Any]] = []
    window_days = intel["settings"]["forecast_window_days"]

    # 1. Redistribution Insights (highest operational value)
    for idx, rec in enumerate(intel["redistribution_recommendations"][:6]):
        insights.append(
            {
                "id": f"insight-red-{idx + 1}",
                "category": "Redistribution",
                "severity": "Critical"
                if rec["recipient_risk"] in ("Critical", "High")
                else "Moderate",
                "title": (
                    f"Transfer {rec['recommended_transfer_quantity']} {rec['unit_of_measurement']} of "
                    f"{rec['medicine_name']}: {rec['source_facility_name']} → {rec['destination_facility_name']}"
                ),
                "what_detected": (
                    f"{rec['destination_facility_name']} is projected to deplete {rec['medicine_name']} "
                    + (
                        f"in approximately {rec['recipient_days_remaining']} days "
                        if rec["recipient_days_remaining"] is not None
                        else "soon "
                    )
                    + f"({rec['recipient_usable_stock']} usable units remaining), while {rec['source_facility_name']} "
                    f"holds {rec['available_donor_surplus']} transferable surplus units."
                ),
                "why_happened": (
                    f"{rec['destination_facility_name']}'s current usable inventory cannot cover consumption "
                    f"over the replenishment lead time plus safety buffer, whereas {rec['source_facility_name']} "
                    f"has excess stock"
                    + (
                        f" including batch {rec['source_batch_number']} expiring in {rec['days_until_batch_expiry']} days."
                        if rec["expiry_units_rescued"] > 0
                        else " beyond its own projected requirement."
                    )
                ),
                "affected_facilities": [
                    rec["destination_facility_name"],
                    rec["source_facility_name"],
                ],
                "evidence": (
                    f"Recipient usable stock: {rec['recipient_usable_stock']} | "
                    f"Recipient deficit: {rec['recipient_predicted_shortage']} | "
                    f"Donor surplus: {rec['available_donor_surplus']} | "
                    f"Batch {rec['source_batch_number']} expiry: {rec['batch_expiry_date']} "
                    f"({rec['remaining_shelf_life_on_arrival_days']}d remaining upon arrival after {rec['estimated_transit_hours']}h transit)."
                ),
                "recommended_action": (
                    f"Propose & approve transfer of {rec['recommended_transfer_quantity']} {rec['unit_of_measurement']} "
                    f"from {rec['source_facility_name']} (Batch {rec['source_batch_number']}) to {rec['destination_facility_name']}."
                ),
                "expected_impact": rec["expected_impact"],
                "assumptions_and_limitations": (
                    f"Assumes recent {window_days}-day consumption rate remains steady, transport completes within "
                    f"{rec['estimated_transit_hours']} hours ({rec['transport_mode']}), and cold-chain/handling constraints are met. "
                    "Transfer requires authorized approval before stock is adjusted."
                ),
                "linked_module": "redistribution",
                "related_medicine": rec["medicine_name"],
            }
        )

    # 2. Stockout Risk Insights
    shortage_preds = [
        p
        for p in intel["predictions"]
        if p["shortage_risk"] in ("Critical", "High")
    ]
    for idx, p in enumerate(shortage_preds[:5]):
        insights.append(
            {
                "id": f"insight-stk-{idx + 1}",
                "category": "Stockout Prediction",
                "severity": p["shortage_risk"],
                "title": (
                    f"{p['shortage_risk']} Shortage Risk: {p['medicine_name']} at {p['facility_name']}"
                ),
                "what_detected": (
                    f"{p['facility_name']} has {p['usable_stock']} usable {p['unit_of_measurement']} of "
                    f"{p['medicine_name']}, expected to run out in {p['days_of_inventory']} days "
                    f"(est. {p['estimated_stockout_date']})."
                ),
                "why_happened": (
                    f"Average daily consumption is {p['average_daily_consumption']} units/day ({p['trend_direction']} trend) "
                    f"with a {p['lead_time_days']}-day supplier lead time. Projected stock after lead time is "
                    f"{p['projected_stock_after_lead_time']} units vs safety stock of {p['safety_stock']} units."
                ),
                "affected_facilities": [p["facility_name"]],
                "evidence": p["methodology"],
                "recommended_action": p["recommended_action"],
                "expected_impact": (
                    f"Timely transfer or expedited PO avoids clinical interruption and maintains the {p['safety_stock']}-unit safety reserve."
                ),
                "assumptions_and_limitations": (
                    f"Forecast uses {p['data_points']} consumption log day(s) over a {window_days}-day window. "
                    + (
                        f"Linear trend R²={p['r2_score']}. "
                        if p["r2_score"] is not None
                        else "Insufficient data points for regression trend fit. "
                    )
                    + "Sudden patient surge or unlogged dispensing will accelerate depletion."
                ),
                "linked_module": "predictions",
                "related_medicine": p["medicine_name"],
            }
        )

    # 3. Expiry Intelligence Insights
    at_risk_batches = [
        e
        for e in intel["expiry_risks"]
        if e["estimated_units_at_risk"] > 0 and e["risk_severity"] in ("Expired", "Critical", "High")
    ]
    for idx, e in enumerate(at_risk_batches[:5]):
        insights.append(
            {
                "id": f"insight-exp-{idx + 1}",
                "category": "Expiry Risk",
                "severity": "Critical" if e["risk_severity"] in ("Expired", "Critical") else "High",
                "title": (
                    f"Expiry Alert: {e['estimated_units_at_risk']:.0f} {e['unit_of_measurement']} of "
                    f"{e['medicine_name']} (Batch {e['batch_number']}) at {e['facility_name']}"
                ),
                "what_detected": (
                    f"Batch {e['batch_number']} ({e['available_units']} units) expires on {e['expiry_date']} "
                    f"({e['days_until_expiry']} days remaining). Approximately {e['estimated_units_at_risk']:.0f} units "
                    f"(${e['estimated_wastage_value']:,.2f} value) may expire unused."
                ),
                "why_happened": (
                    f"At current facility consumption of {e['average_daily_consumption']}/day under FEFO ordering, "
                    f"only {e['expected_consumption_before_expiry']} units are expected to be consumed before expiry."
                ),
                "affected_facilities": [e["facility_name"]],
                "evidence": (
                    f"FEFO batch available: {e['usable_units']} | Expected consumption before expiry: "
                    f"{e['expected_consumption_before_expiry']} | Potential expiry surplus: {e['estimated_units_at_risk']:.1f} units."
                ),
                "recommended_action": e["suggested_action"],
                "expected_impact": (
                    f"Acting before {e['expiry_date']} protects up to ${e['estimated_wastage_value']:,.2f} in medicine value."
                ),
                "assumptions_and_limitations": (
                    "FEFO assumes older batches are always dispensed before newer batches. Transfer is only "
                    "recommended if remaining shelf life upon arrival meets policy minimums."
                ),
                "linked_module": "expiry",
                "related_medicine": e["medicine_name"],
            }
        )

    return insights


def _optional_llm_polish(question: str, grounded_facts: dict[str, Any], deterministic_answer: str) -> tuple[str, str]:
    """
    Optionally summarize grounded analytics facts via an external OpenAI-compatible endpoint
    if OPTIONAL_LLM_API_KEY is configured. Never allows fabrication of numbers or records.
    """
    settings = get_settings()
    if not settings.OPTIONAL_LLM_API_KEY:
        return deterministic_answer, "Deterministic Explainable Analytics Engine"

    model = settings.OPTIONAL_LLM_MODEL or "gpt-4o-mini"
    system_prompt = (
        "You are MediBridge AI's supply chain explainer. Explain ONLY the provided grounded analytics JSON "
        "clearly and concisely for hospital administrators. Never invent quantities, dates, facilities, or approvals."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Question: {question}\n\nGrounded Analytics JSON:\n{json.dumps(grounded_facts, default=str)[:6000]}",
            },
        ],
        "temperature": 0.2,
    }
    try:
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.OPTIONAL_LLM_API_KEY}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            return content, f"Grounded Analytics + Optional LLM ({model})"
    except Exception:
        return deterministic_answer, "Deterministic Explainable Analytics Engine (LLM fallback)"


def answer_supply_question(
    db: Session,
    question: str,
    facility_id: int | None = None,
) -> dict[str, Any]:
    """
    Answer natural-language administrator questions strictly from live database
    and deterministic analytics calculations.
    """
    q = question.strip()
    ql = q.lower()
    intel = compute_supply_intelligence(db, facility_id=facility_id)

    facilities = db.query(Facility).all()
    medicines = db.query(Medicine).all()

    matched_facility = next(
        (f for f in facilities if f.name.lower() in ql or f.code.lower() in ql), None
    )
    matched_medicine = next(
        (m for m in medicines if m.name.lower() in ql or m.generic_name.lower() in ql), None
    )

    grounded: dict[str, Any] = {}
    lines: list[str] = []

    if "run out" in ql or "shortage" in ql or "this week" in ql or "critical" in ql:
        if matched_medicine and "reduce" in ql:
            med_preds = [
                p for p in intel["predictions"] if p["medicine_id"] == matched_medicine.id
            ]
            med_reds = [
                r
                for r in intel["redistribution_recommendations"]
                if r["medicine_id"] == matched_medicine.id
            ]
            med_procs = [
                pr
                for pr in intel["procurement_plans"]
                if pr["medicine_id"] == matched_medicine.id
            ]
            grounded = {
                "medicine": matched_medicine.name,
                "predictions": med_preds,
                "redistribution": med_reds,
                "procurement": med_procs,
            }
            lines.append(f"**Shortage Mitigation Plan for {matched_medicine.name}:**")
            for p in med_preds:
                if p["shortage_risk"] in ("Critical", "High", "Moderate"):
                    lines.append(
                        f"- **{p['facility_name']}**: {p['usable_stock']} {p['unit_of_measurement']} left "
                        f"(~{p['days_of_inventory']} days remaining, {p['shortage_risk']} risk)."
                    )
            if med_reds:
                lines.append("\n**Recommended Inter-Facility Redistributions:**")
                for r in med_reds[:3]:
                    lines.append(
                        f"- Transfer **{r['recommended_transfer_quantity']} {r['unit_of_measurement']}** from "
                        f"**{r['source_facility_name']}** (surplus: {r['available_donor_surplus']}, batch expires {r['batch_expiry_date']}) "
                        f"to **{r['destination_facility_name']}** ({r['estimated_transit_hours']}h transit)."
                    )
            if med_procs:
                lines.append("\n**Procurement Recommendations:**")
                for pr in med_procs[:3]:
                    lines.append(
                        f"- Order **{pr['recommended_order_quantity']} {pr['unit_of_measurement']}** for "
                        f"**{pr['facility_name']}** by {pr['suggested_procurement_date']} "
                        f"(est. ${pr['estimated_purchasing_cost']:,.2f})."
                    )
        else:
            at_risk = [
                p
                for p in intel["predictions"]
                if p["shortage_risk"] in ("Critical", "High")
                or (p["days_of_inventory"] is not None and p["days_of_inventory"] <= 7)
            ]
            if matched_facility:
                at_risk = [p for p in at_risk if p["facility_id"] == matched_facility.id]
            grounded = {"shortages_within_7_days": at_risk[:12]}
            if not at_risk:
                lines.append("No medicines are currently predicted to run out within 7 days.")
            else:
                lines.append(
                    f"**{len(at_risk)} medicine-facility item(s) are projected to run out within 7 days:**"
                )
                for p in at_risk[:10]:
                    lines.append(
                        f"- **{p['medicine_name']}** at **{p['facility_name']}**: {p['usable_stock']} "
                        f"{p['unit_of_measurement']} usable, {p['average_daily_consumption']}/day usage → "
                        f"est. stockout in **{p['days_of_inventory']} days** ({p['estimated_stockout_date']}, {p['shortage_risk']} risk)."
                    )

    elif "surplus" in ql or "excess" in ql:
        reds = intel["redistribution_recommendations"]
        if matched_medicine:
            reds = [r for r in reds if r["medicine_id"] == matched_medicine.id]
        if matched_facility:
            reds = [r for r in reds if r["source_facility_id"] == matched_facility.id]
        grounded = {"surplus_opportunities": reds[:10]}
        if not reds:
            lines.append("No transferable surplus inventory is currently matched to active shortages.")
        else:
            lines.append("**Facilities Currently Holding Transferable Surplus:**")
            seen = set()
            for r in reds:
                key = (r["source_facility_id"], r["medicine_id"])
                if key in seen:
                    continue
                seen.add(key)
                lines.append(
                    f"- **{r['source_facility_name']}** holds **{r['available_donor_surplus']} {r['unit_of_measurement']}** "
                    f"surplus of **{r['medicine_name']}** (usable: {r['source_usable_stock']}); "
                    f"can transfer **{r['recommended_transfer_quantity']}** units to **{r['destination_facility_name']}**."
                )

    elif "expir" in ql:
        exp = [e for e in intel["expiry_risks"] if e["estimated_units_at_risk"] > 0]
        if matched_facility:
            exp = [e for e in exp if e["facility_id"] == matched_facility.id]
        if matched_medicine:
            exp = [e for e in exp if e["medicine_id"] == matched_medicine.id]
        exp.sort(key=lambda x: (-x["estimated_units_at_risk"], x["days_until_expiry"]))
        grounded = {"highest_expiry_risks": exp[:10]}
        if not exp:
            lines.append("No active batches are currently projected to expire before consumption.")
        else:
            lines.append("**Medicines with Highest Expiry Risk (FEFO Analysis):**")
            for e in exp[:8]:
                lines.append(
                    f"- **{e['medicine_name']}** (Batch `{e['batch_number']}`) at **{e['facility_name']}**: "
                    f"**{e['estimated_units_at_risk']:.0f} units at risk** (${e['estimated_wastage_value']:,.2f}), "
                    f"expires in {e['days_until_expiry']} days ({e['expiry_date']}). Action: {e['suggested_action']}."
                )

    elif "procure" in ql or "order" in ql or "buy" in ql:
        plans = intel["procurement_plans"]
        if matched_facility:
            plans = [p for p in plans if p["facility_id"] == matched_facility.id]
        if matched_medicine:
            plans = [p for p in plans if p["medicine_id"] == matched_medicine.id]
        grounded = {"procurement_plans": plans[:12]}
        if not plans:
            lines.append("No procurement orders are currently required for the selected scope.")
        else:
            total_cost = sum(p["estimated_purchasing_cost"] for p in plans)
            lines.append(
                f"**Recommended Procurement Plan ({len(plans)} items, total est. ${total_cost:,.2f}):**"
            )
            for p in plans[:10]:
                lines.append(
                    f"- **{p['medicine_name']}** ({p['facility_name']}): Order **{p['recommended_order_quantity']} "
                    f"{p['unit_of_measurement']}** by {p['suggested_procurement_date']} "
                    f"({p['priority']} priority, est. ${p['estimated_purchasing_cost']:,.2f}; "
                    f"excludes {p['pending_unapproved_transfers']} unapproved incoming transfers)."
                )

    elif "explain" in ql or "redistribut" in ql or "transfer" in ql:
        reds = intel["redistribution_recommendations"]
        if matched_medicine:
            reds = [r for r in reds if r["medicine_id"] == matched_medicine.id]
        if matched_facility:
            reds = [
                r
                for r in reds
                if r["source_facility_id"] == matched_facility.id
                or r["destination_facility_id"] == matched_facility.id
            ]
        grounded = {"top_redistribution": reds[:5]}
        if not reds:
            lines.append("There are no active redistribution recommendations matching your filter.")
        else:
            top = reds[0]
            lines.append(
                f"**Explanation of Top Redistribution Recommendation ({top['medicine_name']}):**"
            )
            lines.append(
                f"- **Route:** {top['source_facility_name']} → {top['destination_facility_name']} "
                f"({top['distance_km']} km, ~{top['estimated_transit_hours']}h via {top['transport_mode']})"
            )
            lines.append(
                f"- **Recommended Quantity:** {top['recommended_transfer_quantity']} {top['unit_of_measurement']} "
                f"from Batch `{top['source_batch_number']}` (expires {top['batch_expiry_date']}, "
                f"{top['remaining_shelf_life_on_arrival_days']}d shelf life on arrival)"
            )
            lines.append(f"- **Why:** {top['reason']}")
            lines.append(f"- **Expected Impact:** {top['expected_impact']}")

    else:
        critical_count = sum(
            1 for p in intel["predictions"] if p["shortage_risk"] in ("Critical", "High")
        )
        expiry_units = sum(e["estimated_units_at_risk"] for e in intel["expiry_risks"])
        red_count = len(intel["redistribution_recommendations"])
        proc_count = len(intel["procurement_plans"])
        grounded = {
            "summary": {
                "shortages_within_7d": critical_count,
                "units_at_expiry_risk": expiry_units,
                "redistribution_opportunities": red_count,
                "procurement_items": proc_count,
            },
            "top_redistribution": intel["redistribution_recommendations"][:2],
        }
        lines.append("**MediBridge AI Supply Network Summary:**")
        lines.append(f"- **Shortages within 7 days:** {critical_count} facility-medicine records")
        lines.append(f"- **Expiry risk:** {expiry_units:.0f} units across active batches")
        lines.append(f"- **Redistribution opportunities:** {red_count} validated transfer routes")
        lines.append(f"- **Procurement items queued:** {proc_count} recommended orders")
        lines.append(
            "\nTry asking: *'Which medicines are likely to run out this week?'*, "
            "*'How can we reduce Medicine X shortages?'*, or *'Explain this redistribution recommendation.'*"
        )

    deterministic_answer = "\n".join(lines)
    final_answer, engine_label = _optional_llm_polish(q, grounded, deterministic_answer)
    return {
        "question": q,
        "answer": final_answer,
        "engine": engine_label,
        "grounded_data": grounded,
    }
