import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import (
    create_session,
    get_current_user,
    get_optional_user,
    hash_password,
    record_audit_log,
    require_admin,
    verify_password,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_peer_transfer_token
from app.models.trust import (
    AuditLog,
    ComplianceRecord,
    DocumentManifest,
    DocumentReplica,
    InventoryItem,
    JournalEntry,
    JournalLine,
    PeerNode,
    Trust,
    TrustBill,
    TrustBuilding,
    TrustEmployee,
    TrustRoom,
    TrustSession,
    TrustUser,
    utcnow,
)
from app.schemas.trust import (
    AuditLogOut,
    ComplianceCreate,
    ComplianceOut,
    DashboardSummaryOut,
    DocumentManifestCreate,
    DocumentManifestOut,
    InventoryItemCreate,
    InventoryItemOut,
    JournalEntryCreate,
    JournalEntryOut,
    LoginRequest,
    LoginResponse,
    PayrollRunIn,
    PeerHeartbeatIn,
    PeerNodeOut,
    ReorderSolveOut,
    ReplicaPeerOut,
    ReplicaRegisterIn,
    RoomAllocateIn,
    TransferTokenOut,
    TrustBillCreate,
    TrustBillOut,
    TrustBillStatusUpdate,
    TrustBuildingCreate,
    TrustBuildingOut,
    TrustCreate,
    TrustEmployeeCreate,
    TrustEmployeeOut,
    TrustOut,
    TrustRoomCreate,
    TrustRoomOut,
    TrustUserCreate,
    TrustUserOut,
)
from app.services.superwiser_client import (
    allocate_room_via_superwiser,
    audit_employee_kyc_via_superwiser,
    compute_bill_via_superwiser,
    compute_salary_via_superwiser,
    run_payroll_via_superwiser,
    solve_inventory_reorder_via_superwiser,
    summarize_rooms_via_superwiser,
)

router = APIRouter(prefix="/api/v1", tags=["TrustWise"])


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_peer_online(last_seen_at: datetime) -> bool:
    delta = (datetime.now(timezone.utc) - _as_utc(last_seen_at)).total_seconds()
    return delta <= settings.PEER_ONLINE_TIMEOUT_SECONDS


def _serialize_peer(peer: PeerNode) -> PeerNodeOut:
    return PeerNodeOut(
        id=peer.id,
        trust_id=peer.trust_id,
        node_name=peer.node_name,
        hostname=peer.hostname,
        lan_ip=peer.lan_ip,
        port=peer.port,
        last_seen_at=_as_utc(peer.last_seen_at),
        is_online=_is_peer_online(peer.last_seen_at),
    )


def _serialize_document(doc: DocumentManifest) -> DocumentManifestOut:
    replicas = [
        ReplicaPeerOut(
            peer_node_id=rep.peer_node.id,
            node_name=rep.peer_node.node_name,
            lan_ip=rep.peer_node.lan_ip,
            port=rep.peer_node.port,
            is_online=_is_peer_online(rep.peer_node.last_seen_at),
            p2p_url=f"http://{rep.peer_node.lan_ip}:{rep.peer_node.port}/p2p/files/{doc.sha256_hash}",
            synced_at=_as_utc(rep.synced_at),
        )
        for rep in doc.replicas
        if rep.peer_node is not None
    ]
    return DocumentManifestOut(
        id=doc.id,
        trust_id=doc.trust_id,
        title=doc.title,
        category=doc.category,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        sha256_hash=doc.sha256_hash,
        uploaded_by=doc.uploaded_by,
        created_at=_as_utc(doc.created_at),
        replicas=replicas,
    )


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "trustwise-api"}


@router.post("/auth/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    trust = await db.scalar(select(Trust).where(Trust.code == payload.trust_code.strip()))
    if not trust:
        raise HTTPException(status_code=401, detail="Invalid Trust code, email, or password")

    user = await db.scalar(
        select(TrustUser).where(TrustUser.trust_id == trust.id, TrustUser.email == payload.email.strip().lower())
    )
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Trust code, email, or password")

    session = await create_session(db, user)
    await record_audit_log(
        db=db,
        trust_id=trust.id,
        actor=user,
        action="USER_LOGIN",
        entity_type="Session",
        entity_id=user.id,
        details=f"{user.full_name} ({user.role}) signed in",
    )
    await db.commit()
    return LoginResponse(token=session.token, user=TrustUserOut.model_validate(user), trust=TrustOut.model_validate(trust))


@router.get("/auth/me", response_model=LoginResponse)
async def auth_me(
    authorization: str | None = Header(default=None),
    user: TrustUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    trust = await db.get(Trust, user.trust_id)
    assert trust is not None
    token = (authorization or "").replace("Bearer ", "").replace("bearer ", "").strip()
    return LoginResponse(token=token, user=TrustUserOut.model_validate(user), trust=TrustOut.model_validate(trust))


@router.post("/auth/logout")
async def auth_logout(
    authorization: str | None = Header(default=None),
    user: TrustUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    token = (authorization or "").replace("Bearer ", "").replace("bearer ", "").strip()
    sess = await db.get(TrustSession, token)
    if sess:
        await db.delete(sess)
    await record_audit_log(
        db=db,
        trust_id=user.trust_id,
        actor=user,
        action="USER_LOGOUT",
        entity_type="Session",
        entity_id=user.id,
        details=f"{user.full_name} signed out",
    )
    await db.commit()
    return {"status": "logged_out"}


@router.get("/users", response_model=list[TrustUserOut])
async def list_trust_users(
    current_user: TrustUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TrustUser]:
    users = (
        await db.scalars(
            select(TrustUser).where(TrustUser.trust_id == current_user.trust_id).order_by(TrustUser.created_at.desc())
        )
    ).all()
    return list(users)


@router.post("/users", response_model=TrustUserOut, status_code=status.HTTP_201_CREATED)
async def create_trust_user(
    payload: TrustUserCreate,
    admin: TrustUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> TrustUser:
    email_norm = payload.email.strip().lower()
    existing = await db.scalar(
        select(TrustUser).where(TrustUser.trust_id == admin.trust_id, TrustUser.email == email_norm)
    )
    if existing:
        raise HTTPException(status_code=409, detail="User with this email already exists in this Trust")

    new_user = TrustUser(
        trust_id=admin.trust_id,
        full_name=payload.full_name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(new_user)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=admin.trust_id,
        actor=admin,
        action="USER_CREATED",
        entity_type="TrustUser",
        entity_id=new_user.id,
        details=f"Added user {new_user.full_name} ({new_user.email}) with role {new_user.role}",
    )
    await db.commit()
    await db.refresh(new_user)
    return new_user


@router.patch("/users/{user_id}/toggle", response_model=TrustUserOut)
async def toggle_trust_user(
    user_id: str,
    admin: TrustUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> TrustUser:
    target = await db.get(TrustUser, user_id)
    if not target or target.trust_id != admin.trust_id:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own active admin account")
    target.is_active = not target.is_active
    await record_audit_log(
        db=db,
        trust_id=admin.trust_id,
        actor=admin,
        action="USER_STATUS_CHANGED",
        entity_type="TrustUser",
        entity_id=target.id,
        details=f"{'Activated' if target.is_active else 'Deactivated'} user {target.full_name} ({target.email})",
    )
    await db.commit()
    await db.refresh(target)
    return target


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    trust_id: str | None = Query(default=None),
    actor_user_id: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLog]:
    effective_trust_id = trust_id or (current_user.trust_id if current_user else None)
    if not effective_trust_id:
        raise HTTPException(status_code=400, detail="trust_id is required")
    stmt = select(AuditLog).where(AuditLog.trust_id == effective_trust_id)
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    logs = (await db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit))).all()
    return list(logs)


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
async def dashboard_summary(
    current_user: TrustUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryOut:
    tid = current_user.trust_id
    docs = (await db.scalars(select(DocumentManifest).where(DocumentManifest.trust_id == tid))).all()
    bills = (await db.scalars(select(TrustBill).where(TrustBill.trust_id == tid))).all()
    inv = (await db.scalars(select(InventoryItem).where(InventoryItem.trust_id == tid))).all()
    peers = (await db.scalars(select(PeerNode).where(PeerNode.trust_id == tid))).all()
    users = (await db.scalars(select(TrustUser).where(TrustUser.trust_id == tid))).all()
    recent = (
        await db.scalars(select(AuditLog).where(AuditLog.trust_id == tid).order_by(AuditLog.created_at.desc()).limit(10))
    ).all()

    pending_bills = [b for b in bills if b.status == "PENDING"]
    low_stock = [i for i in inv if i.current_stock <= i.min_reorder_level]
    online_peers = [p for p in peers if _is_peer_online(p.last_seen_at)]

    return DashboardSummaryOut(
        documents_count=len(docs),
        bills_count=len(bills),
        pending_bills_count=len(pending_bills),
        pending_bills_amount=round(sum(b.net_payable_amount for b in pending_bills), 2),
        inventory_count=len(inv),
        low_stock_count=len(low_stock),
        online_peers_count=len(online_peers),
        users_count=len(users),
        recent_logs=[AuditLogOut.model_validate(r) for r in recent],
    )


@router.post("/trusts", response_model=TrustOut, status_code=status.HTTP_201_CREATED)
async def create_trust(payload: TrustCreate, db: AsyncSession = Depends(get_db)) -> Trust:
    existing = await db.scalar(select(Trust).where(Trust.code == payload.code))
    if existing:
        raise HTTPException(status_code=409, detail="Trust code already exists")
    trust = Trust(**payload.model_dump())
    db.add(trust)
    await db.commit()
    await db.refresh(trust)
    return trust


@router.get("/trusts", response_model=list[TrustOut])
async def list_trusts(db: AsyncSession = Depends(get_db)) -> list[Trust]:
    result = await db.scalars(select(Trust).order_by(Trust.created_at.desc()))
    return list(result.all())


@router.get("/trusts/by-code/{code}", response_model=TrustOut)
async def get_trust_by_code(code: str, db: AsyncSession = Depends(get_db)) -> Trust:
    trust = await db.scalar(select(Trust).where(Trust.code == code))
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")
    return trust


@router.post("/trusts/{trust_id}/compliance", response_model=ComplianceOut, status_code=status.HTTP_201_CREATED)
async def add_compliance_record(
    trust_id: str,
    payload: ComplianceCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> ComplianceRecord:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")
    record = ComplianceRecord(trust_id=trust_id, **payload.model_dump())
    db.add(record)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="COMPLIANCE_RECORD_ADDED",
        entity_type="ComplianceRecord",
        entity_id=record.id,
        details=f"Added {record.filing_type} ({record.fiscal_year}) — {record.status}",
    )
    await db.commit()
    await db.refresh(record)
    return record


@router.get("/trusts/{trust_id}/compliance", response_model=list[ComplianceOut])
async def list_compliance_records(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[ComplianceRecord]:
    result = await db.scalars(
        select(ComplianceRecord).where(ComplianceRecord.trust_id == trust_id).order_by(ComplianceRecord.created_at.desc())
    )
    return list(result.all())


@router.post("/peers/heartbeat", response_model=PeerNodeOut)
async def peer_heartbeat(payload: PeerHeartbeatIn, db: AsyncSession = Depends(get_db)) -> PeerNodeOut:
    trust = await db.get(Trust, payload.trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    peer = await db.scalar(
        select(PeerNode).where(PeerNode.trust_id == payload.trust_id, PeerNode.node_name == payload.node_name)
    )
    if peer is None:
        peer = PeerNode(
            trust_id=payload.trust_id,
            node_name=payload.node_name,
            hostname=payload.hostname,
            lan_ip=payload.lan_ip,
            port=payload.port,
            last_seen_at=utcnow(),
        )
        db.add(peer)
        await db.flush()
    else:
        peer.hostname = payload.hostname
        peer.lan_ip = payload.lan_ip
        peer.port = payload.port
        peer.last_seen_at = utcnow()

    if payload.available_hashes:
        docs = (
            await db.scalars(
                select(DocumentManifest).where(
                    DocumentManifest.trust_id == payload.trust_id,
                    DocumentManifest.sha256_hash.in_(payload.available_hashes),
                )
            )
        ).all()
        for doc in docs:
            existing_rep = await db.scalar(
                select(DocumentReplica).where(
                    DocumentReplica.document_id == doc.id,
                    DocumentReplica.peer_node_id == peer.id,
                )
            )
            if existing_rep is None:
                db.add(DocumentReplica(document_id=doc.id, peer_node_id=peer.id))

    await db.commit()
    await db.refresh(peer)
    return _serialize_peer(peer)


@router.get("/peers", response_model=list[PeerNodeOut])
async def list_peers(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[PeerNodeOut]:
    peers = (await db.scalars(select(PeerNode).where(PeerNode.trust_id == trust_id))).all()
    return [_serialize_peer(p) for p in peers]


@router.post("/documents", response_model=DocumentManifestOut, status_code=status.HTTP_201_CREATED)
async def register_document_manifest(
    payload: DocumentManifestCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentManifestOut:
    """Register metadata for a file stored ONLY on a Trust member's local PC."""
    trust = await db.get(Trust, payload.trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    peer = await db.get(PeerNode, payload.peer_node_id)
    if not peer or peer.trust_id != payload.trust_id:
        raise HTTPException(status_code=404, detail="PeerNode not found for this Trust")

    doc = await db.scalar(
        select(DocumentManifest).where(
            DocumentManifest.trust_id == payload.trust_id,
            DocumentManifest.sha256_hash == payload.sha256_hash,
        )
    )
    if doc is None:
        doc = DocumentManifest(
            trust_id=payload.trust_id,
            title=payload.title,
            category=payload.category,
            original_filename=payload.original_filename,
            mime_type=payload.mime_type,
            file_size=payload.file_size,
            sha256_hash=payload.sha256_hash,
            uploaded_by=payload.uploaded_by,
        )
        db.add(doc)
        await db.flush()
        await record_audit_log(
            db=db,
            trust_id=payload.trust_id,
            actor=current_user,
            actor_name_fallback=payload.uploaded_by,
            actor_role_fallback="MEMBER",
            action="DOCUMENT_UPLOADED",
            entity_type="DocumentManifest",
            entity_id=doc.id,
            details=f"Uploaded '{doc.title}' ({doc.original_filename}) on {peer.node_name}",
        )

    replica = await db.scalar(
        select(DocumentReplica).where(
            DocumentReplica.document_id == doc.id,
            DocumentReplica.peer_node_id == peer.id,
        )
    )
    if replica is None:
        db.add(
            DocumentReplica(
                document_id=doc.id,
                peer_node_id=peer.id,
                local_path_hint=payload.local_path_hint,
            )
        )

    await db.commit()
    loaded = await db.scalar(
        select(DocumentManifest)
        .options(selectinload(DocumentManifest.replicas).selectinload(DocumentReplica.peer_node))
        .where(DocumentManifest.id == doc.id)
    )
    assert loaded is not None
    return _serialize_document(loaded)


@router.post("/trusts/{trust_id}/inventory", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
async def upsert_inventory_item(
    trust_id: str,
    payload: InventoryItemCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> InventoryItem:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    item = await db.scalar(
        select(InventoryItem).where(InventoryItem.trust_id == trust_id, InventoryItem.sku == payload.sku)
    )
    if item is None:
        item = InventoryItem(trust_id=trust_id, **payload.model_dump())
        db.add(item)
        action = "INVENTORY_ADDED"
    else:
        for k, v in payload.model_dump().items():
            setattr(item, k, v)
        action = "INVENTORY_UPDATED"
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action=action,
        entity_type="InventoryItem",
        entity_id=item.id,
        details=f"{item.name} ({item.sku}) stock={item.current_stock}, min={item.min_reorder_level}",
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.get("/trusts/{trust_id}/inventory", response_model=list[InventoryItemOut])
async def list_inventory_items(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[InventoryItem]:
    items = (
        await db.scalars(select(InventoryItem).where(InventoryItem.trust_id == trust_id).order_by(InventoryItem.name))
    ).all()
    return list(items)


@router.post("/trusts/{trust_id}/inventory/solve-reorder", response_model=ReorderSolveOut)
async def solve_trust_inventory_reorder(trust_id: str, db: AsyncSession = Depends(get_db)) -> ReorderSolveOut:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    items = (await db.scalars(select(InventoryItem).where(InventoryItem.trust_id == trust_id))).all()
    payload_items = [
        {
            "item_id": i.id,
            "sku": i.sku,
            "name": i.name,
            "category": i.category,
            "current_stock": i.current_stock,
            "min_reorder_level": i.min_reorder_level,
            "unit_cost": i.unit_cost,
            "expiry_date": i.expiry_date,
        }
        for i in items
    ]
    synced, result = await solve_inventory_reorder_via_superwiser(payload_items)
    return ReorderSolveOut(superwiser_synced=synced, result=result)


@router.post("/trusts/{trust_id}/bills", response_model=TrustBillOut, status_code=status.HTTP_201_CREATED)
async def create_trust_bill(
    trust_id: str,
    payload: TrustBillCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBill:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    synced, computed = await compute_bill_via_superwiser(
        bill_number=payload.bill_number,
        vendor_name=payload.vendor_name,
        vendor_gstin=payload.vendor_gstin or "",
        vendor_pan=payload.vendor_pan or "",
        description=payload.description,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        gst_rate_percent=payload.gst_rate_percent,
        tds_rate_percent=payload.tds_rate_percent,
        is_inter_state=payload.is_inter_state,
    )

    bill = TrustBill(
        trust_id=trust_id,
        bill_number=computed["invoice_number"],
        vendor_name=payload.vendor_name,
        vendor_gstin=payload.vendor_gstin,
        vendor_pan=payload.vendor_pan,
        description=payload.description,
        status="PENDING",
        subtotal_amount=computed["subtotal_amount"],
        total_gst_amount=computed["total_gst_amount"],
        tds_amount=computed["tds_amount"],
        net_payable_amount=computed["net_payable_amount"],
        verification_seal=computed.get("verification_seal"),
        superwiser_synced=synced,
        document_sha256=payload.document_sha256,
    )
    db.add(bill)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BILL_LOGGED",
        entity_type="TrustBill",
        entity_id=bill.id,
        details=f"Logged bill {bill.bill_number} for {bill.vendor_name} (Net ₹{bill.net_payable_amount:.2f})",
    )
    await db.commit()
    await db.refresh(bill)
    return bill


@router.post("/trusts/{trust_id}/employees", response_model=TrustEmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_trust_employee(
    trust_id: str,
    payload: TrustEmployeeCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustEmployee:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    _, kyc = await audit_employee_kyc_via_superwiser(payload.pan, payload.uan, payload.ifsc, payload.bank_account)
    _, sal = await compute_salary_via_superwiser(payload.monthly_gross)

    emp = TrustEmployee(
        trust_id=trust_id,
        employee_code=payload.employee_code.strip(),
        full_name=payload.full_name.strip(),
        designation=payload.designation,
        department=payload.department,
        pan=payload.pan,
        uan=payload.uan,
        ifsc=payload.ifsc,
        bank_account=payload.bank_account,
        monthly_gross=payload.monthly_gross,
        net_in_hand_salary=float(sal.get("net_in_hand_salary", payload.monthly_gross)),
        kyc_verified=bool(kyc.get("is_fully_compliant", False)),
    )
    db.add(emp)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="EMPLOYEE_ADDED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Added employee {emp.full_name} ({emp.employee_code}) · KYC Verified: {emp.kyc_verified}",
    )
    await db.commit()
    await db.refresh(emp)
    return emp


@router.get("/trusts/{trust_id}/employees", response_model=list[TrustEmployeeOut])
async def list_trust_employees(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustEmployee]:
    rows = (
        await db.scalars(
            select(TrustEmployee).where(TrustEmployee.trust_id == trust_id).order_by(TrustEmployee.created_at.desc())
        )
    ).all()
    return list(rows)


@router.post("/employees/{employee_id}/payroll")
async def run_employee_payroll(
    employee_id: str,
    payload: PayrollRunIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    emp = await db.get(TrustEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    synced, result = await run_payroll_via_superwiser(
        {
            "employee_id": emp.id,
            "employee_code": emp.employee_code,
            "employee_name": emp.full_name,
            "payroll_month": payload.payroll_month,
            "payroll_year": payload.payroll_year,
            "monthly_gross": emp.monthly_gross,
            "loss_of_pay_days": payload.loss_of_pay_days,
            "tds_deduction": payload.tds_deduction,
            "incentive_bonus": payload.incentive_bonus,
        }
    )
    await record_audit_log(
        db=db,
        trust_id=emp.trust_id,
        actor=current_user,
        action="PAYROLL_COMPUTED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Computed payroll for {emp.full_name} ({payload.payroll_month}/{payload.payroll_year})",
    )
    await db.commit()
    return {"superwiser_synced": synced, "payroll": result}


@router.post("/trusts/{trust_id}/buildings", response_model=TrustBuildingOut, status_code=status.HTTP_201_CREATED)
async def create_trust_building(
    trust_id: str,
    payload: TrustBuildingCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBuilding:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    bldg = TrustBuilding(trust_id=trust_id, **payload.model_dump())
    db.add(bldg)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BUILDING_ADDED",
        entity_type="TrustBuilding",
        entity_id=bldg.id,
        details=f"Added building {bldg.name} ({bldg.code})",
    )
    await db.commit()
    await db.refresh(bldg)
    return bldg


@router.get("/trusts/{trust_id}/buildings", response_model=list[TrustBuildingOut])
async def list_trust_buildings(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBuilding]:
    rows = (
        await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id).order_by(TrustBuilding.name))
    ).all()
    return list(rows)


@router.post("/trusts/{trust_id}/rooms", response_model=TrustRoomOut, status_code=status.HTTP_201_CREATED)
async def create_trust_room(
    trust_id: str,
    payload: TrustRoomCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustRoom:
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    room = TrustRoom(trust_id=trust_id, **payload.model_dump())
    db.add(room)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="ROOM_ADDED",
        entity_type="TrustRoom",
        entity_id=room.id,
        details=f"Added room {room.room_number} in {bldg.name} (capacity {room.bed_capacity})",
    )
    await db.commit()
    await db.refresh(room)
    return room


@router.get("/trusts/{trust_id}/rooms", response_model=list[TrustRoomOut])
async def list_trust_rooms(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustRoom]:
    rows = (
        await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id).order_by(TrustRoom.room_number))
    ).all()
    return list(rows)


@router.get("/trusts/{trust_id}/rooms/summary")
async def get_trust_rooms_summary(trust_id: str, db: AsyncSession = Depends(get_db)):
    bldgs = {
        b.id: b
        for b in (await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id))).all()
    }
    rooms = (await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id))).all()
    room_payload = [
        {
            "id": r.id,
            "building_code": bldgs[r.building_id].code if r.building_id in bldgs else r.building_id,
            "building_name": bldgs[r.building_id].name if r.building_id in bldgs else "Building",
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, summary = await summarize_rooms_via_superwiser(room_payload)
    return {"superwiser_synced": synced, "summary": summary}


@router.post("/trusts/{trust_id}/rooms/allocate")
async def allocate_trust_room(
    trust_id: str,
    payload: RoomAllocateIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    rooms = (
        await db.scalars(
            select(TrustRoom).where(TrustRoom.trust_id == trust_id, TrustRoom.building_id == bldg.id)
        )
    ).all()
    room_dicts = [
        {
            "id": r.id,
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, result = await allocate_room_via_superwiser(
        {
            "occupant_id": payload.occupant_id,
            "occupant_name": payload.occupant_name,
            "gender": payload.gender,
            "block_code": bldg.code,
            "block_gender_type": bldg.gender_type,
            "rooms": room_dicts,
            "preferred_room_type": payload.preferred_room_type,
        }
    )

    # TrustWise manages its own DB based on the directive returned by SuperWiser
    if result.get("success") and result.get("db_sync_payload"):
        directive = result["db_sync_payload"]["room_update_directive"]
        target_room = next((r for r in rooms if r.room_number == directive["room_number"]), None)
        if target_room is not None:
            target_room.occupied_beds = int(directive["new_occupied_count"])
            await record_audit_log(
                db=db,
                trust_id=trust_id,
                actor=current_user,
                action="ROOM_ALLOCATED",
                entity_type="TrustRoom",
                entity_id=target_room.id,
                details=f"Allocated {payload.occupant_name} to {bldg.name} Room {target_room.room_number}",
            )
            await db.commit()

    return {"superwiser_synced": synced, "result": result}


@router.post("/trusts/{trust_id}/journal-entries", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def create_journal_entry(
    trust_id: str,
    payload: JournalEntryCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> JournalEntry:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    total_debit = round(sum(line.debit for line in payload.lines), 2)
    total_credit = round(sum(line.credit for line in payload.lines), 2)
    if total_debit <= 0 or total_debit != total_credit:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entry must balance: total debit ({total_debit}) != total credit ({total_credit})",
        )

    for line in payload.lines:
        if (line.debit > 0 and line.credit > 0) or (line.debit == 0 and line.credit == 0):
            raise HTTPException(
                status_code=400,
                detail=f"Line '{line.account_name}' must have either a positive debit or a positive credit",
            )

    entry = JournalEntry(
        trust_id=trust_id,
        entry_number=f"JE-{uuid.uuid4().hex[:6].upper()}",
        entry_date=payload.entry_date,
        narration=payload.narration.strip(),
        reference_no=payload.reference_no,
        total_debit=total_debit,
        total_credit=total_credit,
        created_by=current_user.full_name if current_user else "Accountant",
    )
    db.add(entry)
    await db.flush()

    for line in payload.lines:
        db.add(
            JournalLine(
                entry_id=entry.id,
                account_name=line.account_name.strip(),
                account_type=line.account_type,
                debit=round(line.debit, 2),
                credit=round(line.credit, 2),
            )
        )

    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="JOURNAL_ENTRY_POSTED",
        entity_type="JournalEntry",
        entity_id=entry.id,
        details=f"Posted {entry.entry_number}: {entry.narration} (₹{total_debit:.2f})",
    )
    await db.commit()

    loaded = await db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == entry.id)
    )
    assert loaded is not None
    return loaded


@router.get("/trusts/{trust_id}/journal-entries", response_model=list[JournalEntryOut])
async def list_journal_entries(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[JournalEntry]:
    entries = (
        await db.scalars(
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(JournalEntry.trust_id == trust_id)
            .order_by(JournalEntry.created_at.desc())
        )
    ).all()
    return list(entries)


@router.get("/trusts/{trust_id}/bills", response_model=list[TrustBillOut])
async def list_trust_bills(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBill]:
    bills = (
        await db.scalars(
            select(TrustBill).where(TrustBill.trust_id == trust_id).order_by(TrustBill.created_at.desc())
        )
    ).all()
    return list(bills)


@router.patch("/bills/{bill_id}/status", response_model=TrustBillOut)
async def update_bill_status(
    bill_id: str,
    payload: TrustBillStatusUpdate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBill:
    bill = await db.get(TrustBill, bill_id)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    old_status = bill.status
    bill.status = payload.status
    await record_audit_log(
        db=db,
        trust_id=bill.trust_id,
        actor=current_user,
        action="BILL_STATUS_CHANGED",
        entity_type="TrustBill",
        entity_id=bill.id,
        details=f"Updated bill {bill.bill_number} status: {old_status} -> {bill.status}",
    )
    await db.commit()
    await db.refresh(bill)
    return bill


@router.post("/trusts/{trust_id}/employees", response_model=TrustEmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_trust_employee(
    trust_id: str,
    payload: TrustEmployeeCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustEmployee:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    _, kyc = await audit_employee_kyc_via_superwiser(payload.pan, payload.uan, payload.ifsc, payload.bank_account)
    _, sal = await compute_salary_via_superwiser(payload.monthly_gross)

    emp = TrustEmployee(
        trust_id=trust_id,
        employee_code=payload.employee_code.strip(),
        full_name=payload.full_name.strip(),
        designation=payload.designation,
        department=payload.department,
        pan=payload.pan,
        uan=payload.uan,
        ifsc=payload.ifsc,
        bank_account=payload.bank_account,
        monthly_gross=payload.monthly_gross,
        net_in_hand_salary=float(sal.get("net_in_hand_salary", payload.monthly_gross)),
        kyc_verified=bool(kyc.get("is_fully_compliant", False)),
    )
    db.add(emp)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="EMPLOYEE_ADDED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Added employee {emp.full_name} ({emp.employee_code}) · KYC Verified: {emp.kyc_verified}",
    )
    await db.commit()
    await db.refresh(emp)
    return emp


@router.get("/trusts/{trust_id}/employees", response_model=list[TrustEmployeeOut])
async def list_trust_employees(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustEmployee]:
    rows = (
        await db.scalars(
            select(TrustEmployee).where(TrustEmployee.trust_id == trust_id).order_by(TrustEmployee.created_at.desc())
        )
    ).all()
    return list(rows)


@router.post("/employees/{employee_id}/payroll")
async def run_employee_payroll(
    employee_id: str,
    payload: PayrollRunIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    emp = await db.get(TrustEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    synced, result = await run_payroll_via_superwiser(
        {
            "employee_id": emp.id,
            "employee_code": emp.employee_code,
            "employee_name": emp.full_name,
            "payroll_month": payload.payroll_month,
            "payroll_year": payload.payroll_year,
            "monthly_gross": emp.monthly_gross,
            "loss_of_pay_days": payload.loss_of_pay_days,
            "tds_deduction": payload.tds_deduction,
            "incentive_bonus": payload.incentive_bonus,
        }
    )
    await record_audit_log(
        db=db,
        trust_id=emp.trust_id,
        actor=current_user,
        action="PAYROLL_COMPUTED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Computed payroll for {emp.full_name} ({payload.payroll_month}/{payload.payroll_year})",
    )
    await db.commit()
    return {"superwiser_synced": synced, "payroll": result}


@router.post("/trusts/{trust_id}/buildings", response_model=TrustBuildingOut, status_code=status.HTTP_201_CREATED)
async def create_trust_building(
    trust_id: str,
    payload: TrustBuildingCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBuilding:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    bldg = TrustBuilding(trust_id=trust_id, **payload.model_dump())
    db.add(bldg)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BUILDING_ADDED",
        entity_type="TrustBuilding",
        entity_id=bldg.id,
        details=f"Added building {bldg.name} ({bldg.code})",
    )
    await db.commit()
    await db.refresh(bldg)
    return bldg


@router.get("/trusts/{trust_id}/buildings", response_model=list[TrustBuildingOut])
async def list_trust_buildings(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBuilding]:
    rows = (
        await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id).order_by(TrustBuilding.name))
    ).all()
    return list(rows)


@router.post("/trusts/{trust_id}/rooms", response_model=TrustRoomOut, status_code=status.HTTP_201_CREATED)
async def create_trust_room(
    trust_id: str,
    payload: TrustRoomCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustRoom:
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    room = TrustRoom(trust_id=trust_id, **payload.model_dump())
    db.add(room)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="ROOM_ADDED",
        entity_type="TrustRoom",
        entity_id=room.id,
        details=f"Added room {room.room_number} in {bldg.name} (capacity {room.bed_capacity})",
    )
    await db.commit()
    await db.refresh(room)
    return room


@router.get("/trusts/{trust_id}/rooms", response_model=list[TrustRoomOut])
async def list_trust_rooms(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustRoom]:
    rows = (
        await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id).order_by(TrustRoom.room_number))
    ).all()
    return list(rows)


@router.get("/trusts/{trust_id}/rooms/summary")
async def get_trust_rooms_summary(trust_id: str, db: AsyncSession = Depends(get_db)):
    bldgs = {
        b.id: b
        for b in (await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id))).all()
    }
    rooms = (await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id))).all()
    room_payload = [
        {
            "id": r.id,
            "building_code": bldgs[r.building_id].code if r.building_id in bldgs else r.building_id,
            "building_name": bldgs[r.building_id].name if r.building_id in bldgs else "Building",
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, summary = await summarize_rooms_via_superwiser(room_payload)
    return {"superwiser_synced": synced, "summary": summary}


@router.post("/trusts/{trust_id}/rooms/allocate")
async def allocate_trust_room(
    trust_id: str,
    payload: RoomAllocateIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    rooms = (
        await db.scalars(
            select(TrustRoom).where(TrustRoom.trust_id == trust_id, TrustRoom.building_id == bldg.id)
        )
    ).all()
    room_dicts = [
        {
            "id": r.id,
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, result = await allocate_room_via_superwiser(
        {
            "occupant_id": payload.occupant_id,
            "occupant_name": payload.occupant_name,
            "gender": payload.gender,
            "block_code": bldg.code,
            "block_gender_type": bldg.gender_type,
            "rooms": room_dicts,
            "preferred_room_type": payload.preferred_room_type,
        }
    )

    # TrustWise manages its own DB based on the directive returned by SuperWiser
    if result.get("success") and result.get("db_sync_payload"):
        directive = result["db_sync_payload"]["room_update_directive"]
        target_room = next((r for r in rooms if r.room_number == directive["room_number"]), None)
        if target_room is not None:
            target_room.occupied_beds = int(directive["new_occupied_count"])
            await record_audit_log(
                db=db,
                trust_id=trust_id,
                actor=current_user,
                action="ROOM_ALLOCATED",
                entity_type="TrustRoom",
                entity_id=target_room.id,
                details=f"Allocated {payload.occupant_name} to {bldg.name} Room {target_room.room_number}",
            )
            await db.commit()

    return {"superwiser_synced": synced, "result": result}


@router.post("/trusts/{trust_id}/journal-entries", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def create_journal_entry(
    trust_id: str,
    payload: JournalEntryCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> JournalEntry:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    total_debit = round(sum(line.debit for line in payload.lines), 2)
    total_credit = round(sum(line.credit for line in payload.lines), 2)
    if total_debit <= 0 or total_debit != total_credit:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entry must balance: total debit ({total_debit}) != total credit ({total_credit})",
        )

    for line in payload.lines:
        if (line.debit > 0 and line.credit > 0) or (line.debit == 0 and line.credit == 0):
            raise HTTPException(
                status_code=400,
                detail=f"Line '{line.account_name}' must have either a positive debit or a positive credit",
            )

    entry = JournalEntry(
        trust_id=trust_id,
        entry_number=f"JE-{uuid.uuid4().hex[:6].upper()}",
        entry_date=payload.entry_date,
        narration=payload.narration.strip(),
        reference_no=payload.reference_no,
        total_debit=total_debit,
        total_credit=total_credit,
        created_by=current_user.full_name if current_user else "Accountant",
    )
    db.add(entry)
    await db.flush()

    for line in payload.lines:
        db.add(
            JournalLine(
                entry_id=entry.id,
                account_name=line.account_name.strip(),
                account_type=line.account_type,
                debit=round(line.debit, 2),
                credit=round(line.credit, 2),
            )
        )

    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="JOURNAL_ENTRY_POSTED",
        entity_type="JournalEntry",
        entity_id=entry.id,
        details=f"Posted {entry.entry_number}: {entry.narration} (₹{total_debit:.2f})",
    )
    await db.commit()

    loaded = await db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == entry.id)
    )
    assert loaded is not None
    return loaded


@router.get("/trusts/{trust_id}/journal-entries", response_model=list[JournalEntryOut])
async def list_journal_entries(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[JournalEntry]:
    entries = (
        await db.scalars(
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(JournalEntry.trust_id == trust_id)
            .order_by(JournalEntry.created_at.desc())
        )
    ).all()
    return list(entries)


@router.get("/documents", response_model=list[DocumentManifestOut])
async def list_documents(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[DocumentManifestOut]:
    docs = (
        await db.scalars(
            select(DocumentManifest)
            .options(selectinload(DocumentManifest.replicas).selectinload(DocumentReplica.peer_node))
            .where(DocumentManifest.trust_id == trust_id)
            .order_by(DocumentManifest.created_at.desc())
        )
    ).all()
    return [_serialize_document(d) for d in docs]


@router.post("/documents/{document_id}/transfer-token", response_model=TransferTokenOut)
async def issue_transfer_token(document_id: str, db: AsyncSession = Depends(get_db)) -> TransferTokenOut:
    doc = await db.scalar(
        select(DocumentManifest)
        .options(selectinload(DocumentManifest.replicas).selectinload(DocumentReplica.peer_node))
        .where(DocumentManifest.id == document_id)
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document manifest not found")

    token, expires_at = create_peer_transfer_token(doc.sha256_hash, doc.trust_id)
    online_urls = [
        f"http://{rep.peer_node.lan_ip}:{rep.peer_node.port}/p2p/files/{doc.sha256_hash}?token={token}"
        for rep in doc.replicas
        if rep.peer_node is not None and _is_peer_online(rep.peer_node.last_seen_at)
    ]
    return TransferTokenOut(
        document_id=doc.id,
        sha256_hash=doc.sha256_hash,
        trust_id=doc.trust_id,
        token=token,
        expires_at=expires_at,
        online_peer_urls=online_urls,
    )


@router.post("/documents/{document_id}/replicas", response_model=DocumentManifestOut)
async def register_replica(
    document_id: str, payload: ReplicaRegisterIn, db: AsyncSession = Depends(get_db)
) -> DocumentManifestOut:
    doc = await db.get(DocumentManifest, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document manifest not found")
    peer = await db.get(PeerNode, payload.peer_node_id)
    if not peer or peer.trust_id != doc.trust_id:
        raise HTTPException(status_code=404, detail="PeerNode not found for this Trust")

    existing = await db.scalar(
        select(DocumentReplica).where(
            DocumentReplica.document_id == doc.id,
            DocumentReplica.peer_node_id == peer.id,
        )
    )
    if existing is None:
        db.add(
            DocumentReplica(
                document_id=doc.id,
                peer_node_id=peer.id,
                local_path_hint=payload.local_path_hint,
            )
        )
        await db.commit()

    loaded = await db.scalar(
        select(DocumentManifest)
        .options(selectinload(DocumentManifest.replicas).selectinload(DocumentReplica.peer_node))
        .where(DocumentManifest.id == doc.id)
    )
    assert loaded is not None
    return _serialize_document(loaded)


@router.post("/trusts/{trust_id}/inventory", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
async def upsert_inventory_item(
    trust_id: str,
    payload: InventoryItemCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> InventoryItem:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    item = await db.scalar(
        select(InventoryItem).where(InventoryItem.trust_id == trust_id, InventoryItem.sku == payload.sku)
    )
    if item is None:
        item = InventoryItem(trust_id=trust_id, **payload.model_dump())
        db.add(item)
        action = "INVENTORY_ADDED"
    else:
        for k, v in payload.model_dump().items():
            setattr(item, k, v)
        action = "INVENTORY_UPDATED"
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action=action,
        entity_type="InventoryItem",
        entity_id=item.id,
        details=f"{item.name} ({item.sku}) stock={item.current_stock}, min={item.min_reorder_level}",
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.get("/trusts/{trust_id}/inventory", response_model=list[InventoryItemOut])
async def list_inventory_items(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[InventoryItem]:
    items = (
        await db.scalars(select(InventoryItem).where(InventoryItem.trust_id == trust_id).order_by(InventoryItem.name))
    ).all()
    return list(items)


@router.post("/trusts/{trust_id}/inventory/solve-reorder", response_model=ReorderSolveOut)
async def solve_trust_inventory_reorder(trust_id: str, db: AsyncSession = Depends(get_db)) -> ReorderSolveOut:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    items = (await db.scalars(select(InventoryItem).where(InventoryItem.trust_id == trust_id))).all()
    payload_items = [
        {
            "item_id": i.id,
            "sku": i.sku,
            "name": i.name,
            "category": i.category,
            "current_stock": i.current_stock,
            "min_reorder_level": i.min_reorder_level,
            "unit_cost": i.unit_cost,
            "expiry_date": i.expiry_date,
        }
        for i in items
    ]
    synced, result = await solve_inventory_reorder_via_superwiser(payload_items)
    return ReorderSolveOut(superwiser_synced=synced, result=result)


@router.post("/trusts/{trust_id}/bills", response_model=TrustBillOut, status_code=status.HTTP_201_CREATED)
async def create_trust_bill(
    trust_id: str,
    payload: TrustBillCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBill:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    synced, computed = await compute_bill_via_superwiser(
        bill_number=payload.bill_number,
        vendor_name=payload.vendor_name,
        vendor_gstin=payload.vendor_gstin or "",
        vendor_pan=payload.vendor_pan or "",
        description=payload.description,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        gst_rate_percent=payload.gst_rate_percent,
        tds_rate_percent=payload.tds_rate_percent,
        is_inter_state=payload.is_inter_state,
    )

    bill = TrustBill(
        trust_id=trust_id,
        bill_number=computed["invoice_number"],
        vendor_name=payload.vendor_name,
        vendor_gstin=payload.vendor_gstin,
        vendor_pan=payload.vendor_pan,
        description=payload.description,
        status="PENDING",
        subtotal_amount=computed["subtotal_amount"],
        total_gst_amount=computed["total_gst_amount"],
        tds_amount=computed["tds_amount"],
        net_payable_amount=computed["net_payable_amount"],
        verification_seal=computed.get("verification_seal"),
        superwiser_synced=synced,
        document_sha256=payload.document_sha256,
    )
    db.add(bill)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BILL_LOGGED",
        entity_type="TrustBill",
        entity_id=bill.id,
        details=f"Logged bill {bill.bill_number} for {bill.vendor_name} (Net ₹{bill.net_payable_amount:.2f})",
    )
    await db.commit()
    await db.refresh(bill)
    return bill


@router.post("/trusts/{trust_id}/employees", response_model=TrustEmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_trust_employee(
    trust_id: str,
    payload: TrustEmployeeCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustEmployee:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    _, kyc = await audit_employee_kyc_via_superwiser(payload.pan, payload.uan, payload.ifsc, payload.bank_account)
    _, sal = await compute_salary_via_superwiser(payload.monthly_gross)

    emp = TrustEmployee(
        trust_id=trust_id,
        employee_code=payload.employee_code.strip(),
        full_name=payload.full_name.strip(),
        designation=payload.designation,
        department=payload.department,
        pan=payload.pan,
        uan=payload.uan,
        ifsc=payload.ifsc,
        bank_account=payload.bank_account,
        monthly_gross=payload.monthly_gross,
        net_in_hand_salary=float(sal.get("net_in_hand_salary", payload.monthly_gross)),
        kyc_verified=bool(kyc.get("is_fully_compliant", False)),
    )
    db.add(emp)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="EMPLOYEE_ADDED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Added employee {emp.full_name} ({emp.employee_code}) · KYC Verified: {emp.kyc_verified}",
    )
    await db.commit()
    await db.refresh(emp)
    return emp


@router.get("/trusts/{trust_id}/employees", response_model=list[TrustEmployeeOut])
async def list_trust_employees(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustEmployee]:
    rows = (
        await db.scalars(
            select(TrustEmployee).where(TrustEmployee.trust_id == trust_id).order_by(TrustEmployee.created_at.desc())
        )
    ).all()
    return list(rows)


@router.post("/employees/{employee_id}/payroll")
async def run_employee_payroll(
    employee_id: str,
    payload: PayrollRunIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    emp = await db.get(TrustEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    synced, result = await run_payroll_via_superwiser(
        {
            "employee_id": emp.id,
            "employee_code": emp.employee_code,
            "employee_name": emp.full_name,
            "payroll_month": payload.payroll_month,
            "payroll_year": payload.payroll_year,
            "monthly_gross": emp.monthly_gross,
            "loss_of_pay_days": payload.loss_of_pay_days,
            "tds_deduction": payload.tds_deduction,
            "incentive_bonus": payload.incentive_bonus,
        }
    )
    await record_audit_log(
        db=db,
        trust_id=emp.trust_id,
        actor=current_user,
        action="PAYROLL_COMPUTED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Computed payroll for {emp.full_name} ({payload.payroll_month}/{payload.payroll_year})",
    )
    await db.commit()
    return {"superwiser_synced": synced, "payroll": result}


@router.post("/trusts/{trust_id}/buildings", response_model=TrustBuildingOut, status_code=status.HTTP_201_CREATED)
async def create_trust_building(
    trust_id: str,
    payload: TrustBuildingCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBuilding:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    bldg = TrustBuilding(trust_id=trust_id, **payload.model_dump())
    db.add(bldg)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BUILDING_ADDED",
        entity_type="TrustBuilding",
        entity_id=bldg.id,
        details=f"Added building {bldg.name} ({bldg.code})",
    )
    await db.commit()
    await db.refresh(bldg)
    return bldg


@router.get("/trusts/{trust_id}/buildings", response_model=list[TrustBuildingOut])
async def list_trust_buildings(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBuilding]:
    rows = (
        await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id).order_by(TrustBuilding.name))
    ).all()
    return list(rows)


@router.post("/trusts/{trust_id}/rooms", response_model=TrustRoomOut, status_code=status.HTTP_201_CREATED)
async def create_trust_room(
    trust_id: str,
    payload: TrustRoomCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustRoom:
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    room = TrustRoom(trust_id=trust_id, **payload.model_dump())
    db.add(room)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="ROOM_ADDED",
        entity_type="TrustRoom",
        entity_id=room.id,
        details=f"Added room {room.room_number} in {bldg.name} (capacity {room.bed_capacity})",
    )
    await db.commit()
    await db.refresh(room)
    return room


@router.get("/trusts/{trust_id}/rooms", response_model=list[TrustRoomOut])
async def list_trust_rooms(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustRoom]:
    rows = (
        await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id).order_by(TrustRoom.room_number))
    ).all()
    return list(rows)


@router.get("/trusts/{trust_id}/rooms/summary")
async def get_trust_rooms_summary(trust_id: str, db: AsyncSession = Depends(get_db)):
    bldgs = {
        b.id: b
        for b in (await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id))).all()
    }
    rooms = (await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id))).all()
    room_payload = [
        {
            "id": r.id,
            "building_code": bldgs[r.building_id].code if r.building_id in bldgs else r.building_id,
            "building_name": bldgs[r.building_id].name if r.building_id in bldgs else "Building",
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, summary = await summarize_rooms_via_superwiser(room_payload)
    return {"superwiser_synced": synced, "summary": summary}


@router.post("/trusts/{trust_id}/rooms/allocate")
async def allocate_trust_room(
    trust_id: str,
    payload: RoomAllocateIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    rooms = (
        await db.scalars(
            select(TrustRoom).where(TrustRoom.trust_id == trust_id, TrustRoom.building_id == bldg.id)
        )
    ).all()
    room_dicts = [
        {
            "id": r.id,
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, result = await allocate_room_via_superwiser(
        {
            "occupant_id": payload.occupant_id,
            "occupant_name": payload.occupant_name,
            "gender": payload.gender,
            "block_code": bldg.code,
            "block_gender_type": bldg.gender_type,
            "rooms": room_dicts,
            "preferred_room_type": payload.preferred_room_type,
        }
    )

    # TrustWise manages its own DB based on the directive returned by SuperWiser
    if result.get("success") and result.get("db_sync_payload"):
        directive = result["db_sync_payload"]["room_update_directive"]
        target_room = next((r for r in rooms if r.room_number == directive["room_number"]), None)
        if target_room is not None:
            target_room.occupied_beds = int(directive["new_occupied_count"])
            await record_audit_log(
                db=db,
                trust_id=trust_id,
                actor=current_user,
                action="ROOM_ALLOCATED",
                entity_type="TrustRoom",
                entity_id=target_room.id,
                details=f"Allocated {payload.occupant_name} to {bldg.name} Room {target_room.room_number}",
            )
            await db.commit()

    return {"superwiser_synced": synced, "result": result}


@router.post("/trusts/{trust_id}/journal-entries", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def create_journal_entry(
    trust_id: str,
    payload: JournalEntryCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> JournalEntry:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    total_debit = round(sum(line.debit for line in payload.lines), 2)
    total_credit = round(sum(line.credit for line in payload.lines), 2)
    if total_debit <= 0 or total_debit != total_credit:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entry must balance: total debit ({total_debit}) != total credit ({total_credit})",
        )

    for line in payload.lines:
        if (line.debit > 0 and line.credit > 0) or (line.debit == 0 and line.credit == 0):
            raise HTTPException(
                status_code=400,
                detail=f"Line '{line.account_name}' must have either a positive debit or a positive credit",
            )

    entry = JournalEntry(
        trust_id=trust_id,
        entry_number=f"JE-{uuid.uuid4().hex[:6].upper()}",
        entry_date=payload.entry_date,
        narration=payload.narration.strip(),
        reference_no=payload.reference_no,
        total_debit=total_debit,
        total_credit=total_credit,
        created_by=current_user.full_name if current_user else "Accountant",
    )
    db.add(entry)
    await db.flush()

    for line in payload.lines:
        db.add(
            JournalLine(
                entry_id=entry.id,
                account_name=line.account_name.strip(),
                account_type=line.account_type,
                debit=round(line.debit, 2),
                credit=round(line.credit, 2),
            )
        )

    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="JOURNAL_ENTRY_POSTED",
        entity_type="JournalEntry",
        entity_id=entry.id,
        details=f"Posted {entry.entry_number}: {entry.narration} (₹{total_debit:.2f})",
    )
    await db.commit()

    loaded = await db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == entry.id)
    )
    assert loaded is not None
    return loaded


@router.get("/trusts/{trust_id}/journal-entries", response_model=list[JournalEntryOut])
async def list_journal_entries(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[JournalEntry]:
    entries = (
        await db.scalars(
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(JournalEntry.trust_id == trust_id)
            .order_by(JournalEntry.created_at.desc())
        )
    ).all()
    return list(entries)


@router.get("/trusts/{trust_id}/bills", response_model=list[TrustBillOut])
async def list_trust_bills(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBill]:
    bills = (
        await db.scalars(
            select(TrustBill).where(TrustBill.trust_id == trust_id).order_by(TrustBill.created_at.desc())
        )
    ).all()
    return list(bills)


@router.patch("/bills/{bill_id}/status", response_model=TrustBillOut)
async def update_bill_status(
    bill_id: str,
    payload: TrustBillStatusUpdate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBill:
    bill = await db.get(TrustBill, bill_id)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    old_status = bill.status
    bill.status = payload.status
    await record_audit_log(
        db=db,
        trust_id=bill.trust_id,
        actor=current_user,
        action="BILL_STATUS_CHANGED",
        entity_type="TrustBill",
        entity_id=bill.id,
        details=f"Updated bill {bill.bill_number} status: {old_status} -> {bill.status}",
    )
    await db.commit()
    await db.refresh(bill)
    return bill


@router.post("/trusts/{trust_id}/employees", response_model=TrustEmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_trust_employee(
    trust_id: str,
    payload: TrustEmployeeCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustEmployee:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    _, kyc = await audit_employee_kyc_via_superwiser(payload.pan, payload.uan, payload.ifsc, payload.bank_account)
    _, sal = await compute_salary_via_superwiser(payload.monthly_gross)

    emp = TrustEmployee(
        trust_id=trust_id,
        employee_code=payload.employee_code.strip(),
        full_name=payload.full_name.strip(),
        designation=payload.designation,
        department=payload.department,
        pan=payload.pan,
        uan=payload.uan,
        ifsc=payload.ifsc,
        bank_account=payload.bank_account,
        monthly_gross=payload.monthly_gross,
        net_in_hand_salary=float(sal.get("net_in_hand_salary", payload.monthly_gross)),
        kyc_verified=bool(kyc.get("is_fully_compliant", False)),
    )
    db.add(emp)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="EMPLOYEE_ADDED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Added employee {emp.full_name} ({emp.employee_code}) · KYC Verified: {emp.kyc_verified}",
    )
    await db.commit()
    await db.refresh(emp)
    return emp


@router.get("/trusts/{trust_id}/employees", response_model=list[TrustEmployeeOut])
async def list_trust_employees(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustEmployee]:
    rows = (
        await db.scalars(
            select(TrustEmployee).where(TrustEmployee.trust_id == trust_id).order_by(TrustEmployee.created_at.desc())
        )
    ).all()
    return list(rows)


@router.post("/employees/{employee_id}/payroll")
async def run_employee_payroll(
    employee_id: str,
    payload: PayrollRunIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    emp = await db.get(TrustEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    synced, result = await run_payroll_via_superwiser(
        {
            "employee_id": emp.id,
            "employee_code": emp.employee_code,
            "employee_name": emp.full_name,
            "payroll_month": payload.payroll_month,
            "payroll_year": payload.payroll_year,
            "monthly_gross": emp.monthly_gross,
            "loss_of_pay_days": payload.loss_of_pay_days,
            "tds_deduction": payload.tds_deduction,
            "incentive_bonus": payload.incentive_bonus,
        }
    )
    await record_audit_log(
        db=db,
        trust_id=emp.trust_id,
        actor=current_user,
        action="PAYROLL_COMPUTED",
        entity_type="TrustEmployee",
        entity_id=emp.id,
        details=f"Computed payroll for {emp.full_name} ({payload.payroll_month}/{payload.payroll_year})",
    )
    await db.commit()
    return {"superwiser_synced": synced, "payroll": result}


@router.post("/trusts/{trust_id}/buildings", response_model=TrustBuildingOut, status_code=status.HTTP_201_CREATED)
async def create_trust_building(
    trust_id: str,
    payload: TrustBuildingCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustBuilding:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    bldg = TrustBuilding(trust_id=trust_id, **payload.model_dump())
    db.add(bldg)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="BUILDING_ADDED",
        entity_type="TrustBuilding",
        entity_id=bldg.id,
        details=f"Added building {bldg.name} ({bldg.code})",
    )
    await db.commit()
    await db.refresh(bldg)
    return bldg


@router.get("/trusts/{trust_id}/buildings", response_model=list[TrustBuildingOut])
async def list_trust_buildings(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustBuilding]:
    rows = (
        await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id).order_by(TrustBuilding.name))
    ).all()
    return list(rows)


@router.post("/trusts/{trust_id}/rooms", response_model=TrustRoomOut, status_code=status.HTTP_201_CREATED)
async def create_trust_room(
    trust_id: str,
    payload: TrustRoomCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> TrustRoom:
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    room = TrustRoom(trust_id=trust_id, **payload.model_dump())
    db.add(room)
    await db.flush()
    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="ROOM_ADDED",
        entity_type="TrustRoom",
        entity_id=room.id,
        details=f"Added room {room.room_number} in {bldg.name} (capacity {room.bed_capacity})",
    )
    await db.commit()
    await db.refresh(room)
    return room


@router.get("/trusts/{trust_id}/rooms", response_model=list[TrustRoomOut])
async def list_trust_rooms(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[TrustRoom]:
    rows = (
        await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id).order_by(TrustRoom.room_number))
    ).all()
    return list(rows)


@router.get("/trusts/{trust_id}/rooms/summary")
async def get_trust_rooms_summary(trust_id: str, db: AsyncSession = Depends(get_db)):
    bldgs = {
        b.id: b
        for b in (await db.scalars(select(TrustBuilding).where(TrustBuilding.trust_id == trust_id))).all()
    }
    rooms = (await db.scalars(select(TrustRoom).where(TrustRoom.trust_id == trust_id))).all()
    room_payload = [
        {
            "id": r.id,
            "building_code": bldgs[r.building_id].code if r.building_id in bldgs else r.building_id,
            "building_name": bldgs[r.building_id].name if r.building_id in bldgs else "Building",
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, summary = await summarize_rooms_via_superwiser(room_payload)
    return {"superwiser_synced": synced, "summary": summary}


@router.post("/trusts/{trust_id}/rooms/allocate")
async def allocate_trust_room(
    trust_id: str,
    payload: RoomAllocateIn,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    bldg = await db.get(TrustBuilding, payload.building_id)
    if not bldg or bldg.trust_id != trust_id:
        raise HTTPException(status_code=404, detail="Building not found for this Trust")

    rooms = (
        await db.scalars(
            select(TrustRoom).where(TrustRoom.trust_id == trust_id, TrustRoom.building_id == bldg.id)
        )
    ).all()
    room_dicts = [
        {
            "id": r.id,
            "room_number": r.room_number,
            "floor": r.floor,
            "room_type": r.room_type,
            "bed_capacity": r.bed_capacity,
            "occupied_beds": r.occupied_beds,
        }
        for r in rooms
    ]
    synced, result = await allocate_room_via_superwiser(
        {
            "occupant_id": payload.occupant_id,
            "occupant_name": payload.occupant_name,
            "gender": payload.gender,
            "block_code": bldg.code,
            "block_gender_type": bldg.gender_type,
            "rooms": room_dicts,
            "preferred_room_type": payload.preferred_room_type,
        }
    )

    # TrustWise manages its own DB based on the directive returned by SuperWiser
    if result.get("success") and result.get("db_sync_payload"):
        directive = result["db_sync_payload"]["room_update_directive"]
        target_room = next((r for r in rooms if r.room_number == directive["room_number"]), None)
        if target_room is not None:
            target_room.occupied_beds = int(directive["new_occupied_count"])
            await record_audit_log(
                db=db,
                trust_id=trust_id,
                actor=current_user,
                action="ROOM_ALLOCATED",
                entity_type="TrustRoom",
                entity_id=target_room.id,
                details=f"Allocated {payload.occupant_name} to {bldg.name} Room {target_room.room_number}",
            )
            await db.commit()

    return {"superwiser_synced": synced, "result": result}


@router.post("/trusts/{trust_id}/journal-entries", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def create_journal_entry(
    trust_id: str,
    payload: JournalEntryCreate,
    current_user: TrustUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> JournalEntry:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")

    total_debit = round(sum(line.debit for line in payload.lines), 2)
    total_credit = round(sum(line.credit for line in payload.lines), 2)
    if total_debit <= 0 or total_debit != total_credit:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entry must balance: total debit ({total_debit}) != total credit ({total_credit})",
        )

    for line in payload.lines:
        if (line.debit > 0 and line.credit > 0) or (line.debit == 0 and line.credit == 0):
            raise HTTPException(
                status_code=400,
                detail=f"Line '{line.account_name}' must have either a positive debit or a positive credit",
            )

    entry = JournalEntry(
        trust_id=trust_id,
        entry_number=f"JE-{uuid.uuid4().hex[:6].upper()}",
        entry_date=payload.entry_date,
        narration=payload.narration.strip(),
        reference_no=payload.reference_no,
        total_debit=total_debit,
        total_credit=total_credit,
        created_by=current_user.full_name if current_user else "Accountant",
    )
    db.add(entry)
    await db.flush()

    for line in payload.lines:
        db.add(
            JournalLine(
                entry_id=entry.id,
                account_name=line.account_name.strip(),
                account_type=line.account_type,
                debit=round(line.debit, 2),
                credit=round(line.credit, 2),
            )
        )

    await record_audit_log(
        db=db,
        trust_id=trust_id,
        actor=current_user,
        action="JOURNAL_ENTRY_POSTED",
        entity_type="JournalEntry",
        entity_id=entry.id,
        details=f"Posted {entry.entry_number}: {entry.narration} (₹{total_debit:.2f})",
    )
    await db.commit()

    loaded = await db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == entry.id)
    )
    assert loaded is not None
    return loaded


@router.get("/trusts/{trust_id}/journal-entries", response_model=list[JournalEntryOut])
async def list_journal_entries(trust_id: str, db: AsyncSession = Depends(get_db)) -> list[JournalEntry]:
    entries = (
        await db.scalars(
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(JournalEntry.trust_id == trust_id)
            .order_by(JournalEntry.created_at.desc())
        )
    ).all()
    return list(entries)

