import os
import tempfile
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Facility, InventoryBatch, Medicine
from app.seed import seed_demo_data


@pytest.fixture()
def client():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_engine = create_engine(
        f"sqlite:///{path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()
    seed_demo_data(db)
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(path):
        os.remove(path)


def _login(client_obj: TestClient, username: str, password: str) -> str:
    resp = client_obj.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_demo_scenario_medicine_xyz_calculations(client):
    c, _ = client
    token = _login(c, "admin", "Admin@123")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Verify stockout prediction for Medicine X at Facility A (~4 days)
    res = c.get("/api/analytics/stockouts", headers=headers)
    assert res.status_code == 200
    preds = res.json()["predictions"]

    med_x_fac_a = next(
        p
        for p in preds
        if p["medicine_code"] == "MED-X" and p["facility_code"] == "FAC-A"
    )
    assert med_x_fac_a["usable_stock"] == 5
    assert 3.5 <= med_x_fac_a["days_of_inventory"] <= 4.5
    assert med_x_fac_a["shortage_risk"] in ("Critical", "High")

    med_x_fac_b = next(
        p
        for p in preds
        if p["medicine_code"] == "MED-X" and p["facility_code"] == "FAC-B"
    )
    assert med_x_fac_b["usable_stock"] == 100
    assert med_x_fac_b["shortage_risk"] == "Low"

    # 2. Verify zero-consumption medicine does not fabricate stockout date
    mer_fac_d = next(
        p
        for p in preds
        if p["medicine_code"] == "MED-15" and p["facility_code"] == "FAC-D"
    )
    assert mer_fac_d["estimated_stockout_date"] is None
    assert mer_fac_d["shortage_risk"] == "Insufficient Data"

    # 3. Verify Facility B Medicine X expiry risk on Batch MX-B2026-01
    exp_res = c.get("/api/analytics/expiry", headers=headers)
    assert exp_res.status_code == 200
    exp_risks = exp_res.json()["expiry_risks"]
    mx_b_exp = next(
        e for e in exp_risks if e["batch_number"] == "MX-B2026-01"
    )
    assert mx_b_exp["estimated_units_at_risk"] == 27.0

    # Expired batch at Fac E must never be transfer_eligible
    expired_e = next(
        e for e in exp_risks if e["batch_number"] == "OME-E-EXP01"
    )
    assert expired_e["risk_severity"] == "Expired"
    assert expired_e["transfer_eligible"] is False

    # 4. Verify Smart Redistribution identifies Facility B -> Facility A for Medicine X
    red_res = c.get("/api/transfers/recommendations", headers=headers)
    assert red_res.status_code == 200
    recs = red_res.json()["recommendations"]
    mx_b_to_a = next(
        (
            r
            for r in recs
            if r["medicine_name"] == "Medicine X"
            and r["source_facility_code"] == "FAC-B"
            and r["destination_facility_code"] == "FAC-A"
        ),
        None,
    )
    assert mx_b_to_a is not None
    assert 0 < mx_b_to_a["recommended_transfer_quantity"] <= mx_b_to_a["available_donor_surplus"]
    assert mx_b_to_a["recommended_transfer_quantity"] <= mx_b_to_a["recipient_predicted_shortage"]


def test_rbac_and_transfer_workflow(client):
    c, SessionLocal = client
    op_token = _login(c, "operator_a", "Operator@123")
    mgr_token = _login(c, "supply_mgr", "Supply@123")

    op_headers = {"Authorization": f"Bearer {op_token}"}
    mgr_headers = {"Authorization": f"Bearer {mgr_token}"}

    # Inventory operator cannot update system settings
    s_resp = c.put(
        "/api/settings",
        json={
            "forecast_window_days": 30,
            "critical_days_threshold": 3,
            "high_days_threshold": 7,
            "moderate_days_threshold": 15,
            "expiry_alert_days": 30,
            "min_arrival_shelf_life_days": 7,
            "procurement_review_period_days": 14,
            "trend_adjustment_weight": 0.35,
        },
        headers=op_headers,
    )
    assert s_resp.status_code == 403

    # Fetch top Medicine X B->A recommendation
    recs = c.get("/api/transfers/recommendations", headers=mgr_headers).json()["recommendations"]
    rec = next(
        r
        for r in recs
        if r["medicine_name"] == "Medicine X"
        and r["source_facility_code"] == "FAC-B"
        and r["destination_facility_code"] == "FAC-A"
    )

    # Operator at Facility A proposes transfer (dest = Fac A, allowed!)
    create_resp = c.post(
        "/api/transfers",
        json={
            "medicine_id": rec["medicine_id"],
            "source_facility_id": rec["source_facility_id"],
            "destination_facility_id": rec["destination_facility_id"],
            "source_batch_id": rec["source_batch_id"],
            "quantity": 20,
            "reason": "Mitigate Facility A 4-day stockout",
        },
        headers=op_headers,
    )
    assert create_resp.status_code == 201
    transfer_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "Pending Approval"

    # Stock must NOT change while Pending Approval
    db = SessionLocal()
    src_batch = db.get(InventoryBatch, rec["source_batch_id"])
    assert src_batch.available_quantity == 45
    db.close()

    # Operator cannot approve transfer
    deny_approve = c.post(
        f"/api/transfers/{transfer_id}/action",
        json={"action": "approve"},
        headers=op_headers,
    )
    assert deny_approve.status_code == 403

    # Supply Chain Manager approves and completes transfer
    app_resp = c.post(
        f"/api/transfers/{transfer_id}/action",
        json={"action": "approve"},
        headers=mgr_headers,
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "Approved"

    comp_resp = c.post(
        f"/api/transfers/{transfer_id}/action",
        json={"action": "complete"},
        headers=mgr_headers,
    )
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "Completed"

    # Now stock at source batch decreased by 20, and Facility A gained 20
    db = SessionLocal()
    src_batch_after = db.get(InventoryBatch, rec["source_batch_id"])
    assert src_batch_after.available_quantity == 25
    fac_a_batches = (
        db.query(InventoryBatch)
        .filter(
            InventoryBatch.facility_id == rec["destination_facility_id"],
            InventoryBatch.medicine_id == rec["medicine_id"],
        )
        .all()
    )
    assert sum(b.available_quantity for b in fac_a_batches) == 25
    db.close()


def test_cannot_transfer_expired_batch_and_fefo_consumption(client):
    c, SessionLocal = client
    token = _login(c, "admin", "Admin@123")
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    exp_batch = (
        db.query(InventoryBatch)
        .filter(InventoryBatch.batch_number == "OME-E-EXP01")
        .first()
    )
    fac_a = db.query(Facility).filter(Facility.code == "FAC-A").first()
    med_x = db.query(Medicine).filter(Medicine.medicine_code == "MED-X").first()
    db.close()

    # Attempt to propose transfer of expired batch -> 400
    bad_tr = c.post(
        "/api/transfers",
        json={
            "medicine_id": exp_batch.medicine_id,
            "source_facility_id": exp_batch.facility_id,
            "destination_facility_id": fac_a.id,
            "source_batch_id": exp_batch.id,
            "quantity": 5,
        },
        headers=headers,
    )
    assert bad_tr.status_code == 400

    # AI Assistant grounded response check
    ai_resp = c.post(
        "/api/insights/ask",
        json={"question": "Which medicines are likely to run out this week?"},
        headers=headers,
    )
    assert ai_resp.status_code == 200
    assert "Medicine X" in ai_resp.json()["answer"]

    # Record FEFO consumption on Facility A Medicine X (2 units)
    cons_resp = c.post(
        "/api/inventory/consume",
        json={
            "facility_id": fac_a.id,
            "medicine_id": med_x.id,
            "quantity": 2,
            "notes": "Ward usage",
        },
        headers=headers,
    )
    assert cons_resp.status_code == 200
    assert cons_resp.json()["remaining_usable"] == 3


def test_root_and_vercel_cors_preflight(client):
    c, _ = client
    root_resp = c.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "ok"

    preflight = c.options(
        "/api/auth/login",
        headers={
            "Origin": "https://medibridge-ai-demo.vercel.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert (
        preflight.headers.get("access-control-allow-origin")
        == "https://medibridge-ai-demo.vercel.app"
    )

