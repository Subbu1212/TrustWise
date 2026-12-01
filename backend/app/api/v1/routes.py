from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_peer_transfer_token
from app.models.trust import (
    ComplianceRecord,
    DocumentManifest,
    DocumentReplica,
    InventoryItem,
    PeerNode,
    Trust,
    TrustBill,
    utcnow,
)
from app.schemas.trust import (
    ComplianceCreate,
    ComplianceOut,
    DocumentManifestCreate,
    DocumentManifestOut,
    InventoryItemCreate,
    InventoryItemOut,
    PeerHeartbeatIn,
    PeerNodeOut,
    ReorderSolveOut,
    ReplicaPeerOut,
    ReplicaRegisterIn,
    TransferTokenOut,
    TrustBillCreate,
    TrustBillOut,
    TrustBillStatusUpdate,
    TrustCreate,
    TrustOut,
)
from app.services.superwiser_client import (
    compute_bill_via_superwiser,
    solve_inventory_reorder_via_superwiser,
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
    return {"status": "ok", "service": "trustwise-api", "storage_mode": "zero-cloud-local-wifi-mesh"}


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
    trust_id: str, payload: ComplianceCreate, db: AsyncSession = Depends(get_db)
) -> ComplianceRecord:
    trust = await db.get(Trust, trust_id)
    if not trust:
        raise HTTPException(status_code=404, detail="Trust not found")
    record = ComplianceRecord(trust_id=trust_id, **payload.model_dump())
    db.add(record)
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
    payload: DocumentManifestCreate, db: AsyncSession = Depends(get_db)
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
    trust_id: str, payload: InventoryItemCreate, db: AsyncSession = Depends(get_db)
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
    else:
        for k, v in payload.model_dump().items():
            setattr(item, k, v)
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
    trust_id: str, payload: TrustBillCreate, db: AsyncSession = Depends(get_db)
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
    await db.commit()
    await db.refresh(bill)
    return bill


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
    bill_id: str, payload: TrustBillStatusUpdate, db: AsyncSession = Depends(get_db)
) -> TrustBill:
    bill = await db.get(TrustBill, bill_id)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    bill.status = payload.status
    await db.commit()
    await db.refresh(bill)
    return bill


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
    trust_id: str, payload: InventoryItemCreate, db: AsyncSession = Depends(get_db)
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
    else:
        for k, v in payload.model_dump().items():
            setattr(item, k, v)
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
    trust_id: str, payload: TrustBillCreate, db: AsyncSession = Depends(get_db)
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
    await db.commit()
    await db.refresh(bill)
    return bill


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
    bill_id: str, payload: TrustBillStatusUpdate, db: AsyncSession = Depends(get_db)
) -> TrustBill:
    bill = await db.get(TrustBill, bill_id)
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    bill.status = payload.status
    await db.commit()
    await db.refresh(bill)
    return bill

