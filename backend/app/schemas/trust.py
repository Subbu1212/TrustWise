from datetime import datetime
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

