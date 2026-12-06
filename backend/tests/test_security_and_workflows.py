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
from app.security import login_rate_limiter
from app.seed import seed_demo_data


@pytest.fixture()
def client():
    login_rate_limiter.reset()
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
    login_rate_limiter.reset()
    test_engine.dispose()
    if os.path.exists(path):
        os.remove(path)


def _login(c: TestClient, username: str, password: str) -> str:
    resp = c.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_security_headers_idor_and_rate_limiting(client):
    c, SessionLocal = client
    admin_tok = _login(c, "admin", "Admin@123")
    fac_a_tok = _login(c, "fac_admin_a", "Facility@123")
    admin_h = {"Authorization": f"Bearer {admin_tok}"}
    fac_a_h = {"Authorization": f"Bearer {fac_a_tok}"}

    # 1. OWASP security headers present on API responses
    health = c.get("/api/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # 2. Facility Admin A cannot access Facility B details (IDOR protection)
    db = SessionLocal()
    fac_b = db.query(Facility).filter(Facility.code == "FAC-B").first()
    med_x = db.query(Medicine).filter(Medicine.medicine_code == "MED-X").first()
    db.close()

    assert c.get(f"/api/facilities/{fac_b.id}", headers=fac_a_h).status_code == 403
    assert (
        c.get(f"/api/inventory/detail/{fac_b.id}/{med_x.id}", headers=fac_a_h).status_code
        == 403
    )
    assert (
        c.get(
            f"/api/analytics/stockouts/depletion/{fac_b.id}/{med_x.id}",
            headers=fac_a_h,
        ).status_code
        == 403
    )

    # 3. Password complexity enforced when System Admin creates users
    weak_user = c.post(
        "/api/auth/users",
        json={
            "username": "weakuser",
            "full_name": "Weak User",
            "email": "weak@medibridge-demo.org",
            "password": "password",
            "role": "Inventory Operator",
            "facility_id": fac_b.id,
        },
        headers=admin_h,
    )
    assert weak_user.status_code == 422

    # 4. Login rate limiter triggers 429 after repeated failed attempts
    for _ in range(20):
        bad = c.post(
            "/api/auth/login", json={"username": "admin", "password": "WrongPassword1"}
        )
        assert bad.status_code == 401
    throttled = c.post(
        "/api/auth/login", json={"username": "admin", "password": "WrongPassword1"}
    )
    assert throttled.status_code == 429


def test_procurement_lifecycle_and_unapproved_transfer_exclusion(client):
    c, SessionLocal = client
    mgr_tok = _login(c, "supply_mgr", "Supply@123")
    fac_a_tok = _login(c, "fac_admin_a", "Facility@123")
    mgr_h = {"Authorization": f"Bearer {mgr_tok}"}
    fac_a_h = {"Authorization": f"Bearer {fac_a_tok}"}

    db = SessionLocal()
    fac_a = db.query(Facility).filter(Facility.code == "FAC-A").first()
    fac_b = db.query(Facility).filter(Facility.code == "FAC-B").first()
    med_x = db.query(Medicine).filter(Medicine.medicine_code == "MED-X").first()
    db.close()

    # Baseline recommended order qty for Fac A Med X
    plan_before = c.get(f"/api/procurement/plan?facility_id={fac_a.id}", headers=mgr_h).json()
    mx_plan_before = next(p for p in plan_before["plans"] if p["medicine_id"] == med_x.id)

    # Submit a Pending Approval transfer to Fac A for Med X
    tr_resp = c.post(
        "/api/transfers",
        json={
            "medicine_id": med_x.id,
            "source_facility_id": fac_b.id,
            "destination_facility_id": fac_a.id,
            "quantity": 15,
            "reason": "Test unapproved exclusion",
        },
        headers=fac_a_h,
    )
    assert tr_resp.status_code == 201

    # Procurement must NOT subtract the unapproved transfer from recommended order qty
    plan_after = c.get(f"/api/procurement/plan?facility_id={fac_a.id}", headers=mgr_h).json()
    mx_plan_after = next(p for p in plan_after["plans"] if p["medicine_id"] == med_x.id)
    assert mx_plan_after["recommended_order_quantity"] == mx_plan_before["recommended_order_quantity"]
    assert mx_plan_after["pending_unapproved_transfers"] >= 15

    # Create PO as Facility Admin -> starts in Draft
    po_create = c.post(
        "/api/procurement/orders",
        json={
            "facility_id": fac_a.id,
            "medicine_id": med_x.id,
            "quantity": 30,
            "supplier": "MedCore Direct",
            "unit_cost": 18.5,
            "expected_delivery_date": (date.today() + timedelta(days=4)).isoformat(),
        },
        headers=fac_a_h,
    )
    assert po_create.status_code == 201
    po_id = po_create.json()["id"]
    assert po_create.json()["status"] == "Draft"

    # Facility Admin cannot approve PO (403)
    assert (
        c.patch(
            f"/api/procurement/orders/{po_id}",
            json={"status": "Approved"},
            headers=fac_a_h,
        ).status_code
        == 403
    )

    # Supply Chain Manager approves, orders, and marks Received -> creates inventory batch
    assert (
        c.patch(
            f"/api/procurement/orders/{po_id}",
            json={"status": "Approved"},
            headers=mgr_h,
        ).status_code
        == 200
    )
    rec_resp = c.patch(
        f"/api/procurement/orders/{po_id}",
        json={"status": "Received"},
        headers=mgr_h,
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["status"] == "Received"

    db = SessionLocal()
    fac_a_units = sum(
        b.available_quantity
        for b in db.query(InventoryBatch)
        .filter(InventoryBatch.facility_id == fac_a.id, InventoryBatch.medicine_id == med_x.id)
        .all()
    )
    db.close()
    assert fac_a_units == 35


def test_reports_insights_settings_and_date_range_dashboard(client):
    c, _ = client
    admin_tok = _login(c, "admin", "Admin@123")
    headers = {"Authorization": f"Bearer {admin_tok}"}

    # Custom date range on overview dashboard
    end_d = date.today()
    start_d = end_d - timedelta(days=9)
    ov = c.get(
        f"/api/dashboard/overview?start_date={start_d.isoformat()}&end_date={end_d.isoformat()}",
        headers=headers,
    )
    assert ov.status_code == 200
    assert len(ov.json()["consumption_trends"]) == 10

    # All 4 CSV report exports
    for rtype in ("stockouts", "expiry", "procurement", "redistribution"):
        csv_resp = c.get(f"/api/analytics/reports/export/{rtype}", headers=headers)
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers.get("content-type", "")

    # Structured 7-part AI Insights & Q&A queries
    ins_resp = c.get("/api/insights", headers=headers)
    assert ins_resp.status_code == 200
    first = ins_resp.json()["insights"][0]
    for field in (
        "what_detected",
        "why_happened",
        "affected_facilities",
        "evidence",
        "recommended_action",
        "expected_impact",
        "assumptions_and_limitations",
    ):
        assert field in first

    for q in (
        "Which facilities currently have surplus medicines?",
        "Which medicines have the highest expiry risk?",
        "What should Facility A procure this month?",
        "Explain this redistribution recommendation.",
    ):
        qa = c.post("/api/insights/ask", json={"question": q}, headers=headers)
        assert qa.status_code == 200
        assert len(qa.json()["answer"]) > 20

    # Settings validation rejects invalid threshold ordering
    bad_cfg = c.put(
        "/api/settings",
        json={
            "forecast_window_days": 30,
            "critical_days_threshold": 10,
            "high_days_threshold": 7,
            "moderate_days_threshold": 15,
            "expiry_alert_days": 30,
            "min_arrival_shelf_life_days": 7,
            "procurement_review_period_days": 14,
            "trend_adjustment_weight": 0.35,
        },
        headers=headers,
    )
    assert bad_cfg.status_code == 400
