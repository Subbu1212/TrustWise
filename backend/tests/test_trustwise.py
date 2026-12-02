import hashlib
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import hash_password
from app.core.database import Base, get_db
from app.core.security import verify_peer_transfer_token
from app.main import app
from app.models.trust import TrustUser


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        ac._session_maker = session_maker  # type: ignore[attr-defined]
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_trust_mesh_workflow(client: AsyncClient):
    # 1. Health check
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    # 2. Create a Trust
    res = await client.post(
        "/api/v1/trusts",
        json={
            "code": "SEVA-001",
            "name": "Seva Charitable Educational Trust",
            "section_12a_number": "AAATS1234E20214",
            "section_80g_number": "AAATS1234E20215",
        },
    )
    assert res.status_code == 201
    trust_id = res.json()["id"]

    # 3. Add compliance record
    res = await client.post(
        f"/api/v1/trusts/{trust_id}/compliance",
        json={"fiscal_year": "2025-26", "filing_type": "AUDIT_10B", "status": "FILED"},
    )
    assert res.status_code == 201
    assert res.json()["filing_type"] == "AUDIT_10B"

    # 4. Register Accountant-PC & Trustee-PC on office Wi-Fi
    res_a = await client.post(
        "/api/v1/peers/heartbeat",
        json={
            "trust_id": trust_id,
            "node_name": "Accountant-PC",
            "hostname": "acct-win11",
            "lan_ip": "192.168.1.42",
            "port": 8765,
        },
    )
    assert res_a.status_code == 200
    peer_a_id = res_a.json()["id"]

    res_b = await client.post(
        "/api/v1/peers/heartbeat",
        json={
            "trust_id": trust_id,
            "node_name": "Trustee-PC",
            "hostname": "trustee-mac",
            "lan_ip": "192.168.1.55",
            "port": 8765,
        },
    )
    assert res_b.status_code == 200
    peer_b_id = res_b.json()["id"]

    # 5. Accountant-PC uploads a file locally & registers metadata manifest ONLY (zero bytes in DB)
    sample_bytes = b"CONFIDENTIAL_TRUST_AUDIT_FY25_26"
    sha256 = hashlib.sha256(sample_bytes).hexdigest()

    res_doc = await client.post(
        "/api/v1/documents",
        json={
            "trust_id": trust_id,
            "title": "FY 2025-26 Statutory Audit Report",
            "category": "AUDIT_REPORT",
            "original_filename": "FY25_26_Audit.pdf",
            "mime_type": "application/pdf",
            "file_size": len(sample_bytes),
            "sha256_hash": sha256,
            "uploaded_by": "Ramesh (Accountant)",
            "peer_node_id": peer_a_id,
            "local_path_hint": "vault/" + sha256,
        },
    )
    assert res_doc.status_code == 201
    doc = res_doc.json()
    assert len(doc["replicas"]) == 1
    assert doc["replicas"][0]["node_name"] == "Accountant-PC"
    assert doc["replicas"][0]["p2p_url"] == f"http://192.168.1.42:8765/p2p/files/{sha256}"

    # 6. Trustee-PC requests a transfer token to pull the file over Wi-Fi
    res_tok = await client.post(f"/api/v1/documents/{doc['id']}/transfer-token")
    assert res_tok.status_code == 200
    tok_data = res_tok.json()
    assert len(tok_data["online_peer_urls"]) == 1
    assert verify_peer_transfer_token(tok_data["token"], sha256, trust_id) is True

    # 7. After pulling over Wi-Fi, Trustee-PC registers itself as a second replica
    res_rep = await client.post(
        f"/api/v1/documents/{doc['id']}/replicas",
        json={"peer_node_id": peer_b_id},
    )
    assert res_rep.status_code == 200
    assert len(res_rep.json()["replicas"]) == 2

    # 8. Resolve trust by code and verify strict multi-trust isolation
    res_by_code = await client.get("/api/v1/trusts/by-code/SEVA-001")
    assert res_by_code.status_code == 200
    assert res_by_code.json()["id"] == trust_id

    res_t2 = await client.post("/api/v1/trusts", json={"code": "OTHER-002", "name": "Other Trust"})
    assert res_t2.status_code == 201
    t2_id = res_t2.json()["id"]
    assert (await client.get(f"/api/v1/documents?trust_id={t2_id}")).json() == []
    assert (await client.get(f"/api/v1/peers?trust_id={t2_id}")).json() == []

    # 9. Inventory Management + Reorder Check (SuperWiser Inventory Microservice integration)
    res_inv = await client.post(
        f"/api/v1/trusts/{trust_id}/inventory",
        json={
            "sku": "MED-KIT-01",
            "name": "First Aid Medical Kits",
            "category": "MEDICAL",
            "current_stock": 3.0,
            "min_reorder_level": 10.0,
            "unit_cost": 450.0,
        },
    )
    assert res_inv.status_code == 201
    assert res_inv.json()["sku"] == "MED-KIT-01"

    res_reorder = await client.post(f"/api/v1/trusts/{trust_id}/inventory/solve-reorder")
    assert res_reorder.status_code == 200
    assert len(res_reorder.json()["result"]["reorder_alerts"]) == 1

    # 10. Bill Tracking (SuperWiser Financial Audit Microservice integration + local doc hash link)
    res_bill = await client.post(
        f"/api/v1/trusts/{trust_id}/bills",
        json={
            "vendor_name": "Apex Medical Supplies",
            "description": "Medical Kits Purchase",
            "quantity": 10,
            "unit_price": 450.0,
            "gst_rate_percent": 18.0,
            "tds_rate_percent": 2.0,
            "document_sha256": sha256,
        },
    )
    assert res_bill.status_code == 201
    bill = res_bill.json()
    assert bill["subtotal_amount"] == 4500.0
    assert bill["total_gst_amount"] == 810.0
    assert bill["tds_amount"] == 90.0
    assert bill["net_payable_amount"] == 5220.0
    assert bill["document_sha256"] == sha256

    res_bill_status = await client.patch(f"/api/v1/bills/{bill['id']}/status", json={"status": "APPROVED"})
    assert res_bill_status.status_code == 200
    assert res_bill_status.json()["status"] == "APPROVED"

    # 11. Admin Login, User Creation, Role Enforcement & Audit Trail Tracking
    session_maker = client._session_maker  # type: ignore[attr-defined]
    async with session_maker() as db:
        db.add(
            TrustUser(
                trust_id=trust_id,
                full_name="Chief Admin",
                email="admin@seva.org",
                password_hash=hash_password("Secret@123"),
                role="TRUST_ADMIN",
                is_active=True,
            )
        )
        await db.commit()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"trust_code": "SEVA-001", "email": "admin@seva.org", "password": "Secret@123"},
    )
    assert login_res.status_code == 200
    admin_token = login_res.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Admin adds an Accountant user
    add_user_res = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "full_name": "Ramesh Gupta",
            "email": "ramesh@seva.org",
            "password": "User@123",
            "role": "ACCOUNTANT",
        },
    )
    assert add_user_res.status_code == 201
    assert add_user_res.json()["role"] == "ACCOUNTANT"

    # Accountant cannot add users (403)
    acct_login = await client.post(
        "/api/v1/auth/login",
        json={"trust_code": "SEVA-001", "email": "ramesh@seva.org", "password": "User@123"},
    )
    acct_token = acct_login.json()["token"]
    forbidden_res = await client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {acct_token}"},
        json={"full_name": "X", "email": "x@seva.org", "password": "User@123", "role": "STAFF"},
    )
    assert forbidden_res.status_code == 403

    # Audit log tracks who performed which task
    logs_res = await client.get("/api/v1/audit-logs", headers=admin_headers)
    assert logs_res.status_code == 200
    actions = [l["action"] for l in logs_res.json()]
    assert "USER_CREATED" in actions
    assert "USER_LOGIN" in actions

    # Dashboard summary
    dash_res = await client.get("/api/v1/dashboard/summary", headers=admin_headers)
    assert dash_res.status_code == 200
    assert dash_res.json()["users_count"] == 2
    assert dash_res.json()["bills_count"] == 1

    # 12. Employees & Payroll (via SuperWiser Employee API / BYOD)
    emp_res = await client.post(
        f"/api/v1/trusts/{trust_id}/employees",
        headers=admin_headers,
        json={
            "employee_code": "EMP-01",
            "full_name": "Meera Kulkarni",
            "designation": "Warden",
            "department": "Hostel",
            "pan": "ABCDE1234F",
            "uan": "100123456789",
            "ifsc": "SBIN0001234",
            "bank_account": "123456789012",
            "monthly_gross": 35000.0,
        },
    )
    assert emp_res.status_code == 201
    emp = emp_res.json()
    assert emp["kyc_verified"] is True

    pay_res = await client.post(
        f"/api/v1/employees/{emp['id']}/payroll",
        headers=admin_headers,
        json={"payroll_month": 11, "payroll_year": 2026, "loss_of_pay_days": 0},
    )
    assert pay_res.status_code == 200

    # 13. Buildings & Rooms Management (via SuperWiser Room Management API / BYOD)
    bldg_res = await client.post(
        f"/api/v1/trusts/{trust_id}/buildings",
        headers=admin_headers,
        json={"code": "WING-A", "name": "Dharamshala Wing A", "gender_type": "Universal"},
    )
    assert bldg_res.status_code == 201
    bldg_id = bldg_res.json()["id"]

    r1_res = await client.post(
        f"/api/v1/trusts/{trust_id}/rooms",
        headers=admin_headers,
        json={"building_id": bldg_id, "room_number": "101", "floor": 1, "room_type": "Double", "bed_capacity": 2, "occupied_beds": 0},
    )
    assert r1_res.status_code == 201

    sum_res = await client.get(f"/api/v1/trusts/{trust_id}/rooms/summary")
    assert sum_res.status_code == 200
    assert sum_res.json()["summary"]["total_buildings"] == 1
    assert sum_res.json()["summary"]["unoccupied_rooms"] == 1

    alloc_res = await client.post(
        f"/api/v1/trusts/{trust_id}/rooms/allocate",
        headers=admin_headers,
        json={"building_id": bldg_id, "occupant_id": "g-1", "occupant_name": "Guest One"},
    )
    assert alloc_res.status_code == 200
    assert alloc_res.json()["result"]["success"] is True

    sum_after = await client.get(f"/api/v1/trusts/{trust_id}/rooms/summary")
    assert sum_after.json()["summary"]["occupied_beds"] == 1
    assert sum_after.json()["summary"]["partially_occupied_rooms"] == 1

    # 14. General Journal Entries (Double-Entry Accounting)
    bad_je = await client.post(
        f"/api/v1/trusts/{trust_id}/journal-entries",
        headers=admin_headers,
        json={
            "entry_date": "2026-12-02",
            "narration": "Unbalanced test",
            "lines": [
                {"account_name": "Bank - SBI", "account_type": "ASSET", "debit": 5000, "credit": 0},
                {"account_name": "Donation Income", "account_type": "INCOME", "debit": 0, "credit": 4000},
            ],
        },
    )
    assert bad_je.status_code == 400

    good_je = await client.post(
        f"/api/v1/trusts/{trust_id}/journal-entries",
        headers=admin_headers,
        json={
            "entry_date": "2026-12-02",
            "narration": "Received 80G donation via NEFT",
            "reference_no": "REC-80G-001",
            "lines": [
                {"account_name": "Bank - SBI", "account_type": "ASSET", "debit": 25000, "credit": 0},
                {"account_name": "Donation Income (80G)", "account_type": "INCOME", "debit": 0, "credit": 25000},
            ],
        },
    )
    assert good_je.status_code == 201
    assert good_je.json()["total_debit"] == 25000.0
    assert len(good_je.json()["lines"]) == 2

