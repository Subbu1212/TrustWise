import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Trust(Base):
    __tablename__ = "trusts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pan_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    section_12a_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    section_80g_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fcra_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    peers: Mapped[list["PeerNode"]] = relationship(back_populates="trust", cascade="all, delete-orphan")
    documents: Mapped[list["DocumentManifest"]] = relationship(back_populates="trust", cascade="all, delete-orphan")
    compliance_records: Mapped[list["ComplianceRecord"]] = relationship(
        back_populates="trust", cascade="all, delete-orphan"
    )


class ComplianceRecord(Base):
    __tablename__ = "compliance_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trust_id: Mapped[str] = mapped_column(ForeignKey("trusts.id", ondelete="CASCADE"), index=True)
    fiscal_year: Mapped[str] = mapped_column(String(16))
    filing_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    trust: Mapped["Trust"] = relationship(back_populates="compliance_records")


class PeerNode(Base):
    """Represents a Trust member's PC running the local TrustWise Peer Agent on office Wi-Fi."""

    __tablename__ = "peer_nodes"
    __table_args__ = (UniqueConstraint("trust_id", "node_name", name="uq_trust_node_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trust_id: Mapped[str] = mapped_column(ForeignKey("trusts.id", ondelete="CASCADE"), index=True)
    node_name: Mapped[str] = mapped_column(String(100))
    hostname: Mapped[str] = mapped_column(String(120))
    lan_ip: Mapped[str] = mapped_column(String(64))
    port: Mapped[int] = mapped_column(Integer, default=8765)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    trust: Mapped["Trust"] = relationship(back_populates="peers")
    replicas: Mapped[list["DocumentReplica"]] = relationship(back_populates="peer_node", cascade="all, delete-orphan")


class DocumentManifest(Base):
    """Metadata-only document record. Actual file bytes NEVER leave the Trust's local PCs."""

    __tablename__ = "document_manifests"
    __table_args__ = (UniqueConstraint("trust_id", "sha256_hash", name="uq_trust_doc_hash"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trust_id: Mapped[str] = mapped_column(ForeignKey("trusts.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(64), default="GENERAL")
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    file_size: Mapped[int] = mapped_column(Integer)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True)
    uploaded_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    trust: Mapped["Trust"] = relationship(back_populates="documents")
    replicas: Mapped[list["DocumentReplica"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class DocumentReplica(Base):
    """Tracks which local PeerNodes on the office Wi-Fi currently hold a copy of a document."""

    __tablename__ = "document_replicas"
    __table_args__ = (UniqueConstraint("document_id", "peer_node_id", name="uq_doc_peer_replica"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("document_manifests.id", ondelete="CASCADE"), index=True)
    peer_node_id: Mapped[str] = mapped_column(ForeignKey("peer_nodes.id", ondelete="CASCADE"), index=True)
    local_path_hint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped["DocumentManifest"] = relationship(back_populates="replicas")
    peer_node: Mapped["PeerNode"] = relationship(back_populates="replicas")


class InventoryItem(Base):
    """Trust inventory item stored in TrustWise DB; reorder/valuation solved via SuperWiser."""

    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("trust_id", "sku", name="uq_trust_sku"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trust_id: Mapped[str] = mapped_column(ForeignKey("trusts.id", ondelete="CASCADE"), index=True)
    sku: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(64), default="GENERAL")
    current_stock: Mapped[float] = mapped_column(Float, default=0.0)
    min_reorder_level: Mapped[float] = mapped_column(Float, default=10.0)
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    expiry_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TrustBill(Base):
    """Trust vendor bill / voucher tracked in TrustWise DB; GST/TDS & HMAC seal solved via SuperWiser."""

    __tablename__ = "trust_bills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trust_id: Mapped[str] = mapped_column(ForeignKey("trusts.id", ondelete="CASCADE"), index=True)
    bill_number: Mapped[str] = mapped_column(String(64))
    vendor_name: Mapped[str] = mapped_column(String(200))
    vendor_gstin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vendor_pan: Mapped[str | None] = mapped_column(String(20), nullable=True)
    description: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    subtotal_amount: Mapped[float] = mapped_column(Float)
    total_gst_amount: Mapped[float] = mapped_column(Float, default=0.0)
    tds_amount: Mapped[float] = mapped_column(Float, default=0.0)
    net_payable_amount: Mapped[float] = mapped_column(Float)
    verification_seal: Mapped[str | None] = mapped_column(String(128), nullable=True)
    superwiser_synced: Mapped[bool] = mapped_column(default=False)
    document_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

