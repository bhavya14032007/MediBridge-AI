from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models import (
    ActivityLog,
    ConsumptionLog,
    Facility,
    FacilityRoute,
    InventoryBatch,
    InventoryPolicy,
    Medicine,
    PurchaseOrder,
    SystemSetting,
    TransferProposal,
    User,
)
from app.security import (
    ROLE_FACILITY_ADMIN,
    ROLE_INVENTORY_OPERATOR,
    ROLE_SUPPLY_MANAGER,
    ROLE_SYSTEM_ADMIN,
    hash_password,
)


def seed_demo_data(db: Session, force_reset: bool = False) -> None:
    """
    Seed the database with realistic DEMO DATA across 5 healthcare facilities
    and 15 medicines, including the exact Medicine X / Y / Z demonstration scenario.
    """
    if force_reset:
        for model in (
            ActivityLog,
            TransferProposal,
            PurchaseOrder,
            ConsumptionLog,
            InventoryBatch,
            InventoryPolicy,
            FacilityRoute,
            Medicine,
            User,
            Facility,
            SystemSetting,
        ):
            db.query(model).delete()
        db.commit()

    if db.query(Facility).count() > 0:
        return

    today = date.today()
    now = datetime.now(timezone.utc)

    settings = SystemSetting(
        id=1,
        forecast_window_days=30,
        critical_days_threshold=3,
        high_days_threshold=7,
        moderate_days_threshold=15,
        expiry_alert_days=30,
        min_arrival_shelf_life_days=7,
        procurement_review_period_days=14,
        trend_adjustment_weight=0.35,
    )
    db.add(settings)

    facilities = [
        Facility(
            code="FAC-A",
            name="Facility A — Metro General Hospital",
            facility_type="Hospital",
            address="140 Health Sciences Avenue",
            city="Mumbai",
            state="Maharashtra",
            contact_name="Dr. Ananya Rao",
            contact_phone="+91-22-4810-2100",
            contact_email="supply.faca@medibridge-demo.org",
            storage_capacity_units=25000,
            status="Active",
            supported_categories="All",
            is_demo=True,
        ),
        Facility(
            code="FAC-B",
            name="Facility B — Northside Regional Medical Center",
            facility_type="Hospital",
            address="88 Northside Medical Park",
            city="Pune",
            state="Maharashtra",
            contact_name="Rajesh Kulkarni",
            contact_phone="+91-20-6620-3400",
            contact_email="pharmacy.facb@medibridge-demo.org",
            storage_capacity_units=22000,
            status="Active",
            supported_categories="All",
            is_demo=True,
        ),
        Facility(
            code="FAC-C",
            name="Facility C — Eastview Community Health Centre",
            facility_type="Community Health Centre",
            address="214 Eastview Link Road",
            city="Thane",
            state="Maharashtra",
            contact_name="Meera Deshmukh",
            contact_phone="+91-22-2540-8810",
            contact_email="inventory.facc@medibridge-demo.org",
            storage_capacity_units=12000,
            status="Active",
            supported_categories="Antibiotics, Endocrinology, Anticoagulants, Analgesics, Respiratory",
            is_demo=True,
        ),
        Facility(
            code="FAC-D",
            name="Facility D — Valley Primary Health Centre",
            facility_type="Primary Health Centre",
            address="19 Civil Lines Road",
            city="Nashik",
            state="Maharashtra",
            contact_name="Vikram Patil",
            contact_phone="+91-253-2410-550",
            contact_email="clinic.facd@medibridge-demo.org",
            storage_capacity_units=8000,
            status="Active",
            supported_categories="Antibiotics, Analgesics, Cardiovascular, IV Fluids",
            is_demo=True,
        ),
        Facility(
            code="FAC-E",
            name="Facility E — Central Government Medical Store",
            facility_type="Government Medical Store",
            address="Plot 7 Logistics Hub, Vashi",
            city="Navi Mumbai",
            state="Maharashtra",
            contact_name="Sunita Nair",
            contact_phone="+91-22-2789-9900",
            contact_email="depot.face@medibridge-demo.org",
            storage_capacity_units=60000,
            status="Active",
            supported_categories="All",
            is_demo=True,
        ),
    ]
    db.add_all(facilities)
    db.flush()

    fac_a, fac_b, fac_c, fac_d, fac_e = facilities

    # Bidirectional transport network
    route_pairs = [
        (fac_a, fac_b, 148.0, 3.5, True, 400, "Refrigerated Medical Van"),
        (fac_a, fac_c, 28.0, 1.2, True, 500, "City Express Courier"),
        (fac_a, fac_d, 165.0, 4.0, True, 300, "Regional Cold-Chain Van"),
        (fac_a, fac_e, 24.0, 1.0, True, 1000, "Central Depot Shuttle"),
        (fac_b, fac_c, 138.0, 3.2, True, 400, "Refrigerated Medical Van"),
        (fac_b, fac_d, 210.0, 4.8, False, 250, "Standard Medical Van"),
        (fac_b, fac_e, 128.0, 2.8, True, 800, "Regional Cold-Chain Van"),
        (fac_c, fac_d, 152.0, 3.6, True, 300, "Regional Cold-Chain Van"),
        (fac_c, fac_e, 22.0, 1.0, True, 600, "Central Depot Shuttle"),
        (fac_d, fac_e, 160.0, 3.8, True, 500, "Regional Cold-Chain Van"),
    ]
    for f1, f2, dist, hrs, cold, max_u, mode in route_pairs:
        db.add(
            FacilityRoute(
                from_facility_id=f1.id,
                to_facility_id=f2.id,
                distance_km=dist,
                transit_hours=hrs,
                cold_chain_supported=cold,
                max_transfer_units=max_u,
                transport_mode=mode,
            )
        )
        db.add(
            FacilityRoute(
                from_facility_id=f2.id,
                to_facility_id=f1.id,
                distance_km=dist,
                transit_hours=hrs,
                cold_chain_supported=cold,
                max_transfer_units=max_u,
                transport_mode=mode,
            )
        )

    # RBAC Demo Users
    users = [
        User(
            username="admin",
            full_name="Dr. Priya Menon",
            email="admin@medibridge-demo.org",
            role=ROLE_SYSTEM_ADMIN,
            facility_id=None,
            password_hash=hash_password("Admin@123"),
        ),
        User(
            username="supply_mgr",
            full_name="Arjun Verma",
            email="supply@medibridge-demo.org",
            role=ROLE_SUPPLY_MANAGER,
            facility_id=None,
            password_hash=hash_password("Supply@123"),
        ),
        User(
            username="fac_admin_a",
            full_name="Dr. Ananya Rao",
            email="faca.admin@medibridge-demo.org",
            role=ROLE_FACILITY_ADMIN,
            facility_id=fac_a.id,
            password_hash=hash_password("Facility@123"),
        ),
        User(
            username="operator_a",
            full_name="Karthik Iyer",
            email="faca.operator@medibridge-demo.org",
            role=ROLE_INVENTORY_OPERATOR,
            facility_id=fac_a.id,
            password_hash=hash_password("Operator@123"),
        ),
    ]
    db.add_all(users)

    # 15 Medicines
    med_specs = [
        ("MED-X", "Medicine X", "Ceftriaxone Sodium", "Antibiotics", "MedCore Labs", "IV Injection", "1 g Vial", "vials", 18.50, False),
        ("MED-Y", "Medicine Y", "Insulin Glargine", "Endocrinology", "BioHealth Pharma", "Subcutaneous Pen", "100 IU/mL", "pens", 32.00, True),
        ("MED-Z", "Medicine Z", "Enoxaparin Sodium", "Anticoagulants", "Vanguard Therapeutics", "Prefilled Syringe", "40 mg/0.4 mL", "syringes", 24.00, False),
        ("MED-04", "Amoxicillin-Clavulanate 625mg", "Amoxicillin + Clavulanic Acid", "Antibiotics", "MedCore Labs", "Oral Tablet", "625 mg", "packs", 8.20, False),
        ("MED-05", "Paracetamol IV 10mg/mL", "Acetaminophen", "Analgesics", "Apex Generics", "IV Infusion", "100 mL Bottle", "bottles", 4.50, False),
        ("MED-06", "Metformin XR 500mg", "Metformin Hydrochloride", "Endocrinology", "BioHealth Pharma", "Extended-Release Tablet", "500 mg", "strips", 3.40, False),
        ("MED-07", "Azithromycin 500mg", "Azithromycin Dihydrate", "Antibiotics", "MedCore Labs", "Oral Tablet", "500 mg", "packs", 6.75, False),
        ("MED-08", "Omeprazole IV 40mg", "Omeprazole Sodium", "Gastroenterology", "Apex Generics", "IV Vial", "40 mg", "vials", 7.80, False),
        ("MED-09", "Salbutamol Inhaler", "Albuterol Sulfate", "Respiratory", "PulmoCare Ltd", "Metered Dose Inhaler", "100 mcg/puff", "inhalers", 11.20, False),
        ("MED-10", "Atorvastatin 20mg", "Atorvastatin Calcium", "Cardiovascular", "CardioLife Pharma", "Oral Tablet", "20 mg", "strips", 5.60, False),
        ("MED-11", "Ondansetron 4mg/2mL", "Ondansetron Hydrochloride", "Antiemetics", "Apex Generics", "IV Ampoule", "4 mg/2 mL", "ampoules", 3.90, False),
        ("MED-12", "Heparin Sodium 5000 IU", "Heparin Sodium", "Anticoagulants", "Vanguard Therapeutics", "Injection Vial", "5000 IU/mL", "vials", 14.00, True),
        ("MED-13", "Ringer's Lactate 500mL", "Compound Sodium Lactate", "IV Fluids", "FluidCare India", "IV Bag", "500 mL", "bags", 2.80, False),
        ("MED-14", "Epinephrine 1mg/mL", "Adrenaline Bitartrate", "Emergency Care", "CardioLife Pharma", "Injection Ampoule", "1 mg/mL", "ampoules", 9.50, False),
        ("MED-15", "Meropenem 1g", "Meropenem Trihydrate", "Antibiotics", "MedCore Labs", "IV Vial", "1 g", "vials", 29.00, False),
    ]
    medicines: list[Medicine] = []
    for code, name, gen, cat, mfr, dos, strg, uom, cost, cold in med_specs:
        m = Medicine(
            medicine_code=code,
            name=name,
            generic_name=gen,
            category=cat,
            manufacturer=mfr,
            dosage=dos,
            strength=strg,
            unit_of_measurement=uom,
            unit_cost=cost,
            requires_cold_chain=cold,
            is_demo=True,
        )
        medicines.append(m)
    db.add_all(medicines)
    db.flush()

    med_by_code = {m.medicine_code: m for m in medicines}

    def add_policy(fac: Facility, med: Medicine, min_t: int, safety: int, lead: int, sup: str):
        db.add(
            InventoryPolicy(
                facility_id=fac.id,
                medicine_id=med.id,
                min_stock_threshold=min_t,
                safety_stock=safety,
                lead_time_days=lead,
                primary_supplier=sup,
            )
        )

    def add_batch(fac: Facility, med: Medicine, bnum: str, qty: int, exp_days: int, sup: str, reserved: int = 0):
        db.add(
            InventoryBatch(
                facility_id=fac.id,
                medicine_id=med.id,
                batch_number=bnum,
                available_quantity=qty,
                reserved_quantity=reserved,
                expiry_date=today + timedelta(days=exp_days),
                supplier=sup,
                unit_cost=med.unit_cost,
                last_updated=now,
                is_demo=True,
            )
        )

    def add_daily_consumption(fac: Facility, med: Medicine, daily_avg: float, days: int = 60, jitter_pattern: list[float] | None = None):
        pattern = jitter_pattern or [1.0]
        for d in range(days):
            cdate = today - timedelta(days=d)
            mult = pattern[d % len(pattern)]
            qty = round(daily_avg * mult, 2)
            if qty > 0:
                db.add(
                    ConsumptionLog(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity_consumed=qty,
                        consumption_date=cdate,
                        notes="DEMO DATA — Historical daily ward consumption",
                        recorded_by="system_seed",
                        is_demo=True,
                    )
                )

    # =====================================================================
    # 1. EXACT DEMONSTRATION SCENARIO FOR MEDICINE X, Y, Z
    # =====================================================================
    mx, my, mz = med_by_code["MED-X"], med_by_code["MED-Y"], med_by_code["MED-Z"]

    # Medicine X: Fac A = 5 units (~4d stockout), Fac B = 100 units (45 expiring in 18d), Fac C = 20 units
    add_policy(fac_a, mx, min_t=15, safety=10, lead=5, sup="MedCore Direct")
    add_batch(fac_a, mx, "MX-A2026-01", qty=5, exp_days=95, sup="MedCore Direct")
    add_daily_consumption(fac_a, mx, daily_avg=1.25, days=60, jitter_pattern=[1.0, 1.0])  # 5 / 1.25 = 4.0 days!

    add_policy(fac_b, mx, min_t=20, safety=12, lead=5, sup="MedCore Direct")
    add_batch(fac_b, mx, "MX-B2026-01", qty=45, exp_days=18, sup="MedCore Direct")  # 18 * 1.0 = 18 consumed -> 27 expiry risk!
    add_batch(fac_b, mx, "MX-B2026-02", qty=55, exp_days=140, sup="MedCore Direct")
    add_daily_consumption(fac_b, mx, daily_avg=1.0, days=60, jitter_pattern=[1.0])

    add_policy(fac_c, mx, min_t=15, safety=8, lead=5, sup="MedCore Direct")
    add_batch(fac_c, mx, "MX-C2026-01", qty=20, exp_days=75, sup="MedCore Direct")
    add_daily_consumption(fac_c, mx, daily_avg=0.8, days=60, jitter_pattern=[0.8, 1.2])

    # Medicine Y: Fac A = 80 units, Fac B = 10 units, Fac C = 15 units
    add_policy(fac_a, my, min_t=25, safety=15, lead=6, sup="BioHealth ColdChain")
    add_batch(fac_a, my, "MY-A2026-01", qty=35, exp_days=20, sup="BioHealth ColdChain")
    add_batch(fac_a, my, "MY-A2026-02", qty=45, exp_days=115, sup="BioHealth ColdChain")
    add_daily_consumption(fac_a, my, daily_avg=1.0, days=60, jitter_pattern=[1.0])

    add_policy(fac_b, my, min_t=25, safety=14, lead=6, sup="BioHealth ColdChain")
    add_batch(fac_b, my, "MY-B2026-01", qty=10, exp_days=80, sup="BioHealth ColdChain")
    add_daily_consumption(fac_b, my, daily_avg=2.0, days=60, jitter_pattern=[1.0])  # 10 / 2 = 5.0 days

    add_policy(fac_c, my, min_t=18, safety=10, lead=6, sup="BioHealth ColdChain")
    add_batch(fac_c, my, "MY-C2026-01", qty=15, exp_days=68, sup="BioHealth ColdChain")
    add_daily_consumption(fac_c, my, daily_avg=1.2, days=60, jitter_pattern=[1.0])

    # Medicine Z: Fac A = 20 units, Fac B = 15 units, Fac C = 120 units
    add_policy(fac_a, mz, min_t=18, safety=10, lead=4, sup="Vanguard Logistics")
    add_batch(fac_a, mz, "MZ-A2026-01", qty=20, exp_days=90, sup="Vanguard Logistics")
    add_daily_consumption(fac_a, mz, daily_avg=1.0, days=60, jitter_pattern=[1.0])

    add_policy(fac_b, mz, min_t=25, safety=15, lead=4, sup="Vanguard Logistics")
    add_batch(fac_b, mz, "MZ-B2026-01", qty=15, exp_days=72, sup="Vanguard Logistics")
    add_daily_consumption(fac_b, mz, daily_avg=2.5, days=60, jitter_pattern=[1.0])  # 15 / 2.5 = 6.0 days

    add_policy(fac_c, mz, min_t=25, safety=12, lead=4, sup="Vanguard Logistics")
    add_batch(fac_c, mz, "MZ-C2026-01", qty=50, exp_days=22, sup="Vanguard Logistics")
    add_batch(fac_c, mz, "MZ-C2026-02", qty=70, exp_days=135, sup="Vanguard Logistics")
    add_daily_consumption(fac_c, mz, daily_avg=1.0, days=60, jitter_pattern=[1.0])

    # Fac D & Fac E coverage for X, Y, Z
    add_policy(fac_d, mx, min_t=12, safety=6, lead=6, sup="MedCore Direct")
    add_batch(fac_d, mx, "MX-D2026-01", qty=18, exp_days=85, sup="MedCore Direct")
    add_daily_consumption(fac_d, mx, daily_avg=0.5, days=60)

    add_policy(fac_e, mx, min_t=50, safety=25, lead=5, sup="MedCore Direct")
    add_batch(fac_e, mx, "MX-E2026-01", qty=140, exp_days=150, sup="MedCore Direct")
    add_daily_consumption(fac_e, mx, daily_avg=2.0, days=60)

    add_policy(fac_e, my, min_t=40, safety=20, lead=6, sup="BioHealth ColdChain")
    add_batch(fac_e, my, "MY-E2026-01", qty=95, exp_days=120, sup="BioHealth ColdChain")
    add_daily_consumption(fac_e, my, daily_avg=1.5, days=60)

    add_policy(fac_e, mz, min_t=40, safety=20, lead=4, sup="Vanguard Logistics")
    add_batch(fac_e, mz, "MZ-E2026-01", qty=110, exp_days=145, sup="Vanguard Logistics")
    add_daily_consumption(fac_e, mz, daily_avg=1.5, days=60)

    # =====================================================================
    # 2. ADDITIONAL REALISTIC INVENTORY ACROSS REMAINING 12 MEDICINES
    # =====================================================================
    # Critical (<= 3 days) at Fac A: Epinephrine (MED-14) = 6 units, 2.5/day -> 2.4 days
    m14 = med_by_code["MED-14"]
    add_policy(fac_a, m14, min_t=25, safety=12, lead=3, sup="CardioLife Express")
    add_batch(fac_a, m14, "EPI-A01", qty=6, exp_days=110, sup="CardioLife Express")
    add_daily_consumption(fac_a, m14, daily_avg=2.5, days=60, jitter_pattern=[0.8, 1.0, 1.2])

    add_policy(fac_e, m14, min_t=40, safety=20, lead=3, sup="CardioLife Express")
    add_batch(fac_e, m14, "EPI-E01", qty=130, exp_days=28, sup="CardioLife Express")
    add_daily_consumption(fac_e, m14, daily_avg=1.5, days=60)

    # Critical at Fac D: Salbutamol (MED-09) = 0 units (Out of Stock)
    m09 = med_by_code["MED-09"]
    add_policy(fac_d, m09, min_t=20, safety=10, lead=5, sup="PulmoCare Ltd")
    add_batch(fac_d, m09, "SAL-D01", qty=0, exp_days=60, sup="PulmoCare Ltd")
    add_daily_consumption(fac_d, m09, daily_avg=1.5, days=60)

    add_policy(fac_c, m09, min_t=20, safety=10, lead=5, sup="PulmoCare Ltd")
    add_batch(fac_c, m09, "SAL-C01", qty=85, exp_days=45, sup="PulmoCare Ltd")
    add_daily_consumption(fac_c, m09, daily_avg=1.0, days=60)

    # High / Expiry alert batches across remaining medicines
    extra_matrix = [
        (fac_a, "MED-04", "AMX-A01", 90, 75, 25, 12, 4, 2.5),
        (fac_b, "MED-04", "AMX-B01", 32, 12, 25, 12, 4, 2.2),
        (fac_a, "MED-05", "PCM-A01", 180, 50, 60, 30, 3, 5.0),
        (fac_c, "MED-05", "PCM-C01", 28, 6, 40, 20, 3, 3.0),   # 0-7d expiry bucket
        (fac_d, "MED-06", "MET-D01", 110, 140, 40, 20, 5, 2.0),
        (fac_a, "MED-07", "AZI-A01", 22, 42, 20, 10, 4, 2.0),   # Moderate (11d)
        (fac_e, "MED-07", "AZI-E01", 160, 100, 40, 20, 4, 2.0),
        (fac_b, "MED-08", "OME-B01", 40, 14, 20, 10, 5, 1.2),   # 8-15d expiry bucket
        (fac_a, "MED-10", "ATO-A01", 130, 180, 40, 20, 5, 2.2),
        (fac_b, "MED-11", "OND-B01", 75, 65, 30, 15, 4, 2.0),
        (fac_a, "MED-12", "HEP-A01", 45, 55, 20, 10, 5, 1.8),
        (fac_e, "MED-12", "HEP-E01", 120, 130, 30, 15, 5, 1.5),
        (fac_a, "MED-13", "RL-A01", 240, 95, 80, 40, 3, 8.0),
        (fac_d, "MED-13", "RL-D01", 30, 52, 40, 20, 3, 4.0),   # 7.5d -> Moderate
        (fac_e, "MED-13", "RL-E01", 420, 110, 100, 50, 3, 6.0),
    ]
    for fac, mcode, bnum, qty, exp_d, min_t, saf, lead, adc in extra_matrix:
        med = med_by_code[mcode]
        add_policy(fac, med, min_t=min_t, safety=saf, lead=lead, sup=f"{med.manufacturer} Supply")
        add_batch(fac, med, bnum, qty=qty, exp_days=exp_d, sup=f"{med.manufacturer} Supply")
        add_daily_consumption(fac, med, daily_avg=adc, days=60, jitter_pattern=[0.85, 1.0, 1.15])

    # Already expired batch at Fac E to validate safety check (never recommend transferring expired stock)
    m08 = med_by_code["MED-08"]
    add_policy(fac_e, m08, min_t=30, safety=15, lead=5, sup="Apex Generics")
    add_batch(fac_e, m08, "OME-E-EXP01", qty=14, exp_days=-4, sup="Apex Generics")
    add_batch(fac_e, m08, "OME-E-NEW02", qty=90, exp_days=120, sup="Apex Generics")
    add_daily_consumption(fac_e, m08, daily_avg=1.5, days=60)

    # Zero-consumption / Insufficient data medicine (Meropenem MED-15 at Fac D)
    m15 = med_by_code["MED-15"]
    add_policy(fac_d, m15, min_t=10, safety=5, lead=6, sup="MedCore Labs")
    add_batch(fac_d, m15, "MER-D01", qty=16, exp_days=105, sup="MedCore Labs")
    # Intentionally no consumption logs for Fac D + MED-15

    add_policy(fac_a, m15, min_t=15, safety=8, lead=6, sup="MedCore Labs")
    add_batch(fac_a, m15, "MER-A01", qty=36, exp_days=88, sup="MedCore Labs")
    add_daily_consumption(fac_a, m15, daily_avg=1.2, days=60)

    # Confirmed Purchase Order (incoming stock for Azithromycin at Fac A)
    db.add(
        PurchaseOrder(
            po_number="PO-2026-1001",
            facility_id=fac_a.id,
            medicine_id=med_by_code["MED-07"].id,
            quantity=40,
            supplier="MedCore Labs",
            unit_cost=med_by_code["MED-07"].unit_cost,
            status="Ordered",
            expected_delivery_date=today + timedelta(days=3),
            created_by="supply_mgr",
            approved_by="admin",
            notes="DEMO DATA — Confirmed replenishment order",
            is_demo=True,
        )
    )
    db.add(
        PurchaseOrder(
            po_number="PO-2026-1002",
            facility_id=fac_b.id,
            medicine_id=med_by_code["MED-04"].id,
            quantity=50,
            supplier="MedCore Labs",
            unit_cost=med_by_code["MED-04"].unit_cost,
            status="Draft",
            expected_delivery_date=today + timedelta(days=5),
            created_by="fac_admin_a",
            notes="DEMO DATA — Draft procurement pending approval",
            is_demo=True,
        )
    )

    # Seeded historical Completed transfer & one Pending Approval example
    db.add(
        TransferProposal(
            transfer_code="TRF-2026-0901",
            medicine_id=med_by_code["MED-13"].id,
            source_facility_id=fac_e.id,
            destination_facility_id=fac_a.id,
            quantity=60,
            status="Completed",
            estimated_transit_hours=1.0,
            reason="DEMO DATA — Routine regional replenishment from central medical store",
            expected_impact="Maintained 14-day IV fluid reserve at Facility A",
            requested_by="fac_admin_a",
            approved_by="supply_mgr",
            created_at=now - timedelta(days=3),
            updated_at=now - timedelta(days=2),
        )
    )

    # Activity Feed
    activities = [
        ActivityLog(
            event_type="forecast",
            title="Critical Shortage Alert: Medicine X at Facility A",
            description="DEMO DATA — Predictive engine flagged Medicine X (~4.0 days remaining) at Facility A and matched surplus from Facility B.",
            facility_id=fac_a.id,
            actor="MediBridge Engine",
            severity="critical",
            created_at=now - timedelta(minutes=25),
        ),
        ActivityLog(
            event_type="expiry",
            title="FEFO Expiry Risk Detected: Batch MX-B2026-01",
            description="DEMO DATA — 45 units of Medicine X at Facility B expire in 18 days (~27 units potential surplus at 1.0/day).",
            facility_id=fac_b.id,
            actor="MediBridge Engine",
            severity="warning",
            created_at=now - timedelta(hours=2),
        ),
        ActivityLog(
            event_type="transfer",
            title="Transfer TRF-2026-0901 Completed",
            description="DEMO DATA — 60 bags of Ringer's Lactate transferred from Facility E to Facility A.",
            facility_id=fac_a.id,
            actor="supply_mgr",
            severity="success",
            created_at=now - timedelta(days=2),
        ),
        ActivityLog(
            event_type="procurement",
            title="Purchase Order PO-2026-1001 Ordered",
            description="DEMO DATA — 40 packs of Azithromycin 500mg ordered for Facility A (expected in 3 days).",
            facility_id=fac_a.id,
            actor="supply_mgr",
            severity="info",
            created_at=now - timedelta(days=1),
        ),
    ]
    db.add_all(activities)
    db.commit()
