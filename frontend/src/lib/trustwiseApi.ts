export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8002/api/v1").replace(/\/$/, "");
export const PEER_BASE = (process.env.NEXT_PUBLIC_PEER_URL || "http://127.0.0.1:8765").replace(/\/$/, "");

export interface Trust {
  id: string;
  code: string;
  name: string;
  registration_number?: string | null;
  section_12a_number?: string | null;
  section_80g_number?: string | null;
  fcra_number?: string | null;
  created_at: string;
}

export type UserRole = "TRUST_ADMIN" | "TRUSTEE" | "ACCOUNTANT" | "AUDITOR" | "STAFF";

export interface TrustUser {
  id: string;
  trust_id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthSession {
  token: string;
  user: TrustUser;
  trust: Trust;
}

export interface AuditLog {
  id: string;
  trust_id: string;
  actor_user_id?: string | null;
  actor_name: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  details: string;
  created_at: string;
}

export interface DashboardSummary {
  documents_count: number;
  bills_count: number;
  pending_bills_count: number;
  pending_bills_amount: number;
  inventory_count: number;
  low_stock_count: number;
  online_peers_count: number;
  users_count: number;
  recent_logs: AuditLog[];
}

export interface PeerNode {
  id: string;
  trust_id: string;
  node_name: string;
  hostname: string;
  lan_ip: string;
  port: number;
  last_seen_at: string;
  is_online: boolean;
}

export interface ReplicaPeer {
  peer_node_id: string;
  node_name: string;
  lan_ip: string;
  port: number;
  is_online: boolean;
  p2p_url: string;
  synced_at: string;
}

export interface DocumentManifest {
  id: string;
  trust_id: string;
  title: string;
  category: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  sha256_hash: string;
  uploaded_by: string;
  created_at: string;
  replicas: ReplicaPeer[];
}

export interface TransferTokenResponse {
  document_id: string;
  sha256_hash: string;
  trust_id: string;
  token: string;
  expires_at: number;
  online_peer_urls: string[];
}

export interface ComplianceRecord {
  id: string;
  trust_id: string;
  fiscal_year: string;
  filing_type: string;
  status: string;
  notes?: string | null;
  created_at: string;
}

export interface InventoryItem {
  id: string;
  trust_id: string;
  sku: string;
  name: string;
  category: string;
  current_stock: number;
  min_reorder_level: number;
  unit_cost: number;
  expiry_date?: string | null;
  updated_at: string;
}

export interface ReorderAlert {
  sku: string;
  name: string;
  current_stock: number;
  min_reorder_level: number;
  deficit_to_reorder: number;
  urgency: string;
}

export interface ReorderSolveResponse {
  superwiser_synced: boolean;
  result: {
    reorder_alerts: ReorderAlert[];
  };
}

export interface TrustBill {
  id: string;
  trust_id: string;
  bill_number: string;
  vendor_name: string;
  description: string;
  status: "PENDING" | "APPROVED" | "PAID";
  subtotal_amount: number;
  total_gst_amount: number;
  tds_amount: number;
  net_payable_amount: number;
  verification_seal?: string | null;
  superwiser_synced: boolean;
  document_sha256?: string | null;
  created_at: string;
}

export interface TrustEmployee {
  id: string;
  trust_id: string;
  employee_code: string;
  full_name: string;
  designation: string;
  department: string;
  pan?: string | null;
  uan?: string | null;
  ifsc?: string | null;
  monthly_gross: number;
  net_in_hand_salary: number;
  kyc_verified: boolean;
  created_at: string;
}

export interface TrustBuilding {
  id: string;
  trust_id: string;
  code: string;
  name: string;
  gender_type: string;
  created_at: string;
}

export interface TrustRoom {
  id: string;
  trust_id: string;
  building_id: string;
  room_number: string;
  floor: number;
  room_type: string;
  bed_capacity: number;
  occupied_beds: number;
  created_at: string;
}

export interface BuildingOccupancyDetail {
  building_code: string;
  building_name: string;
  total_rooms: number;
  occupied_rooms: number;
  partially_occupied_rooms: number;
  unoccupied_rooms: number;
  total_beds: number;
  occupied_beds: number;
  vacant_beds: number;
}

export interface RoomOccupancySummary {
  total_buildings: number;
  total_rooms: number;
  occupied_rooms: number;
  partially_occupied_rooms: number;
  unoccupied_rooms: number;
  total_beds: number;
  occupied_beds: number;
  vacant_beds: number;
  occupancy_rate_pct: number;
  buildings: BuildingOccupancyDetail[];
}

export interface JournalLine {
  id?: string;
  account_name: string;
  account_type: "ASSET" | "LIABILITY" | "INCOME" | "EXPENSE" | "CORPUS";
  debit: number;
  credit: number;
}

export interface JournalEntry {
  id: string;
  trust_id: string;
  entry_number: string;
  entry_date: string;
  narration: string;
  reference_no?: string | null;
  total_debit: number;
  total_credit: number;
  created_by: string;
  created_at: string;
  lines: JournalLine[];
}

function authHeaders(token: string, extra?: Record<string, string>): Record<string, string> {
  return {
    Authorization: `Bearer ${token}`,
    ...(extra ?? {}),
  };
}

async function parseError(res: Response, fallback: string): Promise<Error> {
  try {
    const body = await res.json();
    if (body?.detail) return new Error(String(body.detail));
  } catch {
    // ignore
  }
  return new Error(`${fallback} (${res.status})`);
}

export async function login(trustCode: string, email: string, password: string): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trust_code: trustCode, email, password }),
  });
  if (!res.ok) throw await parseError(res, "Sign in failed");
  return res.json();
}

export async function fetchMe(token: string): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/me`, { headers: authHeaders(token) });
  if (!res.ok) throw await parseError(res, "Session expired");
  return res.json();
}

export async function logout(token: string): Promise<void> {
  await fetch(`${API_BASE}/auth/logout`, { method: "POST", headers: authHeaders(token) }).catch(() => undefined);
}

export async function fetchDashboardSummary(token: string): Promise<DashboardSummary> {
  const res = await fetch(`${API_BASE}/dashboard/summary`, { headers: authHeaders(token) });
  if (!res.ok) throw await parseError(res, "Failed to load dashboard");
  return res.json();
}

export async function fetchUsers(token: string): Promise<TrustUser[]> {
  const res = await fetch(`${API_BASE}/users`, { headers: authHeaders(token) });
  if (!res.ok) throw await parseError(res, "Failed to load users");
  return res.json();
}

export async function createUser(
  token: string,
  payload: { full_name: string; email: string; password: string; role: UserRole }
): Promise<TrustUser> {
  const res = await fetch(`${API_BASE}/users`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to create user");
  return res.json();
}

export async function toggleUserStatus(token: string, userId: string): Promise<TrustUser> {
  const res = await fetch(`${API_BASE}/users/${encodeURIComponent(userId)}/toggle`, {
    method: "PATCH",
    headers: authHeaders(token),
  });
  if (!res.ok) throw await parseError(res, "Failed to update user");
  return res.json();
}

export async function fetchAuditLogs(token: string, actorUserId?: string): Promise<AuditLog[]> {
  const params = actorUserId ? `?actor_user_id=${encodeURIComponent(actorUserId)}` : "";
  const res = await fetch(`${API_BASE}/audit-logs${params}`, { headers: authHeaders(token) });
  if (!res.ok) throw await parseError(res, "Failed to load activity log");
  return res.json();
}

export async function fetchPeers(trustId: string): Promise<PeerNode[]> {
  const res = await fetch(`${API_BASE}/peers?trust_id=${encodeURIComponent(trustId)}`);
  if (!res.ok) throw await parseError(res, "Failed to load workstations");
  return res.json();
}

export async function ensureLocalPeerRegistered(trustId: string): Promise<PeerNode> {
  const stRes = await fetch(`${PEER_BASE}/local/status`);
  if (!stRes.ok) throw new Error("Local workstation file agent is not running on port 8765");
  const st = await stRes.json();
  const hbRes = await fetch(`${API_BASE}/peers/heartbeat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trust_id: trustId,
      node_name: st.node_name,
      hostname: st.node_name,
      lan_ip: st.lan_ip,
      port: st.port,
      available_hashes: st.stored_hashes,
    }),
  });
  if (!hbRes.ok) throw await parseError(hbRes, "Failed to register workstation");
  return hbRes.json();
}

export async function uploadDocumentLocally(
  token: string,
  trustId: string,
  uploadedBy: string,
  file: File,
  title: string,
  category: string
): Promise<void> {
  const peer = await ensureLocalPeerRegistered(trustId);
  const fd = new FormData();
  fd.append("file", file);
  fd.append("title", title || file.name);
  fd.append("category", category);
  fd.append("uploaded_by", uploadedBy);
  fd.append("trust_id", trustId);
  fd.append("peer_node_id", peer.id);

  const upRes = await fetch(`${PEER_BASE}/local/upload`, { method: "POST", body: fd });
  if (!upRes.ok) throw await parseError(upRes, "Local upload failed");
  const upData = await upRes.json();

  // Also ensure audit trail attributes the upload to the logged-in user
  await fetch(`${API_BASE}/documents`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({
      trust_id: trustId,
      title: title || file.name,
      category,
      original_filename: file.name,
      mime_type: file.type || "application/octet-stream",
      file_size: upData.file_size,
      sha256_hash: upData.sha256_hash,
      uploaded_by: uploadedBy,
      peer_node_id: peer.id,
      local_path_hint: upData.local_path,
    }),
  });
}

export async function fetchDocuments(trustId: string): Promise<DocumentManifest[]> {
  const res = await fetch(`${API_BASE}/documents?trust_id=${encodeURIComponent(trustId)}`);
  if (!res.ok) throw await parseError(res, "Failed to load documents");
  return res.json();
}

export async function requestTransferToken(documentId: string): Promise<TransferTokenResponse> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}/transfer-token`, {
    method: "POST",
  });
  if (!res.ok) throw await parseError(res, "Failed to prepare download");
  return res.json();
}

export async function fetchCompliance(trustId: string): Promise<ComplianceRecord[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/compliance`);
  if (!res.ok) throw await parseError(res, "Failed to load compliance records");
  return res.json();
}

export async function createCompliance(
  token: string,
  trustId: string,
  payload: { fiscal_year: string; filing_type: string; status: string; notes?: string }
): Promise<ComplianceRecord> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/compliance`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to save compliance record");
  return res.json();
}

export async function fetchInventory(trustId: string): Promise<InventoryItem[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/inventory`);
  if (!res.ok) throw await parseError(res, "Failed to load inventory");
  return res.json();
}

export async function upsertInventoryItem(
  token: string,
  trustId: string,
  item: { sku: string; name: string; category: string; current_stock: number; min_reorder_level: number; unit_cost: number }
): Promise<InventoryItem> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/inventory`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(item),
  });
  if (!res.ok) throw await parseError(res, "Failed to save inventory item");
  return res.json();
}

export async function solveInventoryReorder(trustId: string): Promise<ReorderSolveResponse> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/inventory/solve-reorder`, {
    method: "POST",
  });
  if (!res.ok) throw await parseError(res, "Failed to check stock levels");
  return res.json();
}

export async function fetchBills(trustId: string): Promise<TrustBill[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/bills`);
  if (!res.ok) throw await parseError(res, "Failed to load bills");
  return res.json();
}

export async function createTrustBill(
  token: string,
  trustId: string,
  bill: {
    vendor_name: string;
    description: string;
    quantity: number;
    unit_price: number;
    gst_rate_percent: number;
    tds_rate_percent: number;
  }
): Promise<TrustBill> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/bills`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(bill),
  });
  if (!res.ok) throw await parseError(res, "Failed to create bill");
  return res.json();
}

export async function updateBillStatus(
  token: string,
  billId: string,
  status: "PENDING" | "APPROVED" | "PAID"
): Promise<TrustBill> {
  const res = await fetch(`${API_BASE}/bills/${encodeURIComponent(billId)}/status`, {
    method: "PATCH",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw await parseError(res, "Failed to update bill status");
  return res.json();
}

export async function fetchEmployees(trustId: string): Promise<TrustEmployee[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/employees`);
  if (!res.ok) throw await parseError(res, "Failed to load employees");
  return res.json();
}

export async function createEmployee(
  token: string,
  trustId: string,
  payload: {
    employee_code: string;
    full_name: string;
    designation: string;
    department: string;
    pan?: string;
    uan?: string;
    ifsc?: string;
    bank_account?: string;
    monthly_gross: number;
  }
): Promise<TrustEmployee> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/employees`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to add employee");
  return res.json();
}

export async function fetchBuildings(trustId: string): Promise<TrustBuilding[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/buildings`);
  if (!res.ok) throw await parseError(res, "Failed to load buildings");
  return res.json();
}

export async function createBuilding(
  token: string,
  trustId: string,
  payload: { code: string; name: string; gender_type: string }
): Promise<TrustBuilding> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/buildings`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to add building");
  return res.json();
}

export async function fetchRooms(trustId: string): Promise<TrustRoom[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/rooms`);
  if (!res.ok) throw await parseError(res, "Failed to load rooms");
  return res.json();
}

export async function createRoom(
  token: string,
  trustId: string,
  payload: {
    building_id: string;
    room_number: string;
    floor: number;
    room_type: string;
    bed_capacity: number;
    occupied_beds: number;
  }
): Promise<TrustRoom> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/rooms`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to add room");
  return res.json();
}

export async function fetchRoomsSummary(trustId: string): Promise<{ superwiser_synced: boolean; summary: RoomOccupancySummary }> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/rooms/summary`);
  if (!res.ok) throw await parseError(res, "Failed to load room summary");
  return res.json();
}

export async function allocateRoom(
  token: string,
  trustId: string,
  payload: { building_id: string; occupant_id: string; occupant_name: string; preferred_room_type?: string }
): Promise<{ superwiser_synced: boolean; result: { success: boolean; message: string } }> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/rooms/allocate`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to allocate room");
  return res.json();
}

export async function fetchJournalEntries(trustId: string): Promise<JournalEntry[]> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/journal-entries`);
  if (!res.ok) throw await parseError(res, "Failed to load journal entries");
  return res.json();
}

export async function createJournalEntry(
  token: string,
  trustId: string,
  payload: { entry_date: string; narration: string; reference_no?: string; lines: JournalLine[] }
): Promise<JournalEntry> {
  const res = await fetch(`${API_BASE}/trusts/${encodeURIComponent(trustId)}/journal-entries`, {
    method: "POST",
    headers: authHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res, "Failed to post journal entry");
  return res.json();
}
