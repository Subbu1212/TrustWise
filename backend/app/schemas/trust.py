from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class TrustCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=200)
    registration_number: str | None = None
    pan_number: str | None = None
    section_12a_number: str | None = None
    section_80g_number: str | None = None
    fcra_number: str | None = None


class TrustOut(TrustCreate):
    id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ComplianceCreate(BaseModel):
    fiscal_year: str = Field(..., examples=["2025-26"])
    filing_type: str = Field(..., examples=["AUDIT_10B"])
    status: str = Field(default="PENDING")
    notes: str | None = None


class ComplianceOut(ComplianceCreate):
    id: str
    trust_id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PeerHeartbeatIn(BaseModel):
    trust_id: str
    node_name: str
    hostname: str
    lan_ip: str
    port: int = 8765
    available_hashes: list[str] = Field(default_factory=list)


class PeerNodeOut(BaseModel):
    id: str
    trust_id: str
    node_name: str
    hostname: str
    lan_ip: str
    port: int
    last_seen_at: datetime
    is_online: bool = True
    model_config = ConfigDict(from_attributes=True)


class DocumentManifestCreate(BaseModel):
    trust_id: str
    title: str
    category: str = "GENERAL"
    original_filename: str
    mime_type: str = "application/octet-stream"
    file_size: int = Field(..., ge=0)
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    uploaded_by: str
    peer_node_id: str
    local_path_hint: str | None = None


class ReplicaPeerOut(BaseModel):
    peer_node_id: str
    node_name: str
    lan_ip: str
    port: int
    is_online: bool
    p2p_url: str
    synced_at: datetime


class DocumentManifestOut(BaseModel):
    id: str
    trust_id: str
    title: str
    category: str
    original_filename: str
    mime_type: str
    file_size: int
    sha256_hash: str
    uploaded_by: str
    created_at: datetime
    replicas: list[ReplicaPeerOut] = Field(default_factory=list)


class ReplicaRegisterIn(BaseModel):
    peer_node_id: str
    local_path_hint: str | None = None


class TransferTokenOut(BaseModel):
    document_id: str
    sha256_hash: str
    trust_id: str
    token: str
    expires_at: int
    online_peer_urls: list[str]


class InventoryItemCreate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = "GENERAL"
    current_stock: float = Field(..., ge=0)
    min_reorder_level: float = Field(default=10.0, ge=0)
    unit_cost: float = Field(default=0.0, ge=0)
    expiry_date: str | None = None


class InventoryItemOut(InventoryItemCreate):
    id: str
    trust_id: str
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReorderSolveOut(BaseModel):
    superwiser_synced: bool
    result: dict[str, Any]


class TrustBillCreate(BaseModel):
    bill_number: str | None = None
    vendor_name: str = Field(..., min_length=1, max_length=200)
    vendor_gstin: str | None = ""
    vendor_pan: str | None = ""
    description: str = Field(..., min_length=1, max_length=255)
    quantity: float = Field(default=1.0, gt=0)
    unit_price: float = Field(..., ge=0)
    gst_rate_percent: float = Field(default=18.0, ge=0, le=28)
    tds_rate_percent: float = Field(default=0.0, ge=0, le=30)
    is_inter_state: bool = False
    document_sha256: str | None = None


class TrustBillStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(PENDING|APPROVED|PAID)$")


class TrustBillOut(BaseModel):
    id: str
    trust_id: str
    bill_number: str
    vendor_name: str
    vendor_gstin: str | None = None
    vendor_pan: str | None = None
    description: str
    status: str
    subtotal_amount: float
    total_gst_amount: float
    tds_amount: float
    net_payable_amount: float
    verification_seal: str | None = None
    superwiser_synced: bool
    document_sha256: str | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    trust_code: str = Field(..., min_length=2, max_length=32)
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=4)


class TrustUserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=6)
    role: str = Field(default="ACCOUNTANT", pattern="^(TRUST_ADMIN|TRUSTEE|ACCOUNTANT|AUDITOR|STAFF)$")


class TrustUserOut(BaseModel):
    id: str
    trust_id: str
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class LoginResponse(BaseModel):
    token: str
    user: TrustUserOut
    trust: TrustOut


class AuditLogOut(BaseModel):
    id: str
    trust_id: str
    actor_user_id: str | None = None
    actor_name: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: str | None = None
    details: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DashboardSummaryOut(BaseModel):
    documents_count: int
    bills_count: int
    pending_bills_count: int
    pending_bills_amount: float
    inventory_count: int
    low_stock_count: int
    online_peers_count: int
    users_count: int
    recent_logs: list[AuditLogOut]


class TrustEmployeeCreate(BaseModel):
    employee_code: str = Field(..., min_length=1, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=120)
    designation: str = "Staff"
    department: str = "Operations"
    pan: str | None = None
    uan: str | None = None
    ifsc: str | None = None
    bank_account: str | None = None
    monthly_gross: float = Field(..., gt=0)


class TrustEmployeeOut(BaseModel):
    id: str
    trust_id: str
    employee_code: str
    full_name: str
    designation: str
    department: str
    pan: str | None = None
    uan: str | None = None
    ifsc: str | None = None
    monthly_gross: float
    net_in_hand_salary: float
    kyc_verified: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PayrollRunIn(BaseModel):
    payroll_month: int = Field(..., ge=1, le=12)
    payroll_year: int = Field(..., ge=2000, le=2100)
    loss_of_pay_days: float = 0.0
    tds_deduction: float = 0.0
    incentive_bonus: float = 0.0


class TrustBuildingCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=2, max_length=160)
    gender_type: str = "Universal"


class TrustBuildingOut(TrustBuildingCreate):
    id: str
    trust_id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TrustRoomCreate(BaseModel):
    building_id: str
    room_number: str = Field(..., min_length=1, max_length=32)
    floor: int = 1
    room_type: str = "Double"
    bed_capacity: int = Field(default=2, ge=1)
    occupied_beds: int = Field(default=0, ge=0)


class TrustRoomOut(TrustRoomCreate):
    id: str
    trust_id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RoomAllocateIn(BaseModel):
    building_id: str
    occupant_id: str
    occupant_name: str
    gender: str = "Universal"
    preferred_room_type: str | None = None


class JournalLineIn(BaseModel):
    account_name: str = Field(..., min_length=1, max_length=120)
    account_type: str = Field(default="EXPENSE", pattern="^(ASSET|LIABILITY|INCOME|EXPENSE|CORPUS)$")
    debit: float = Field(default=0.0, ge=0)
    credit: float = Field(default=0.0, ge=0)


class JournalLineOut(JournalLineIn):
    id: str
    model_config = ConfigDict(from_attributes=True)


class JournalEntryCreate(BaseModel):
    entry_date: str = Field(..., min_length=8, max_length=16)
    narration: str = Field(..., min_length=2, max_length=255)
    reference_no: str | None = None
    lines: list[JournalLineIn] = Field(..., min_length=2)


class JournalEntryOut(BaseModel):
    id: str
    trust_id: str
    entry_number: str
    entry_date: str
    narration: str
    reference_no: str | None = None
    total_debit: float
    total_credit: float
    created_by: str
    created_at: datetime
    lines: list[JournalLineOut]
    model_config = ConfigDict(from_attributes=True)

