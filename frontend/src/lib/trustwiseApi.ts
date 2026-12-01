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

export interface LocalPeerStatus {
  node_name: string;
  trust_id: string;
  lan_ip: string;
  port: number;
  vault_dir: string;
  stored_hashes: string[];
  discovered_lan_peers: number;
}

export async function fetchTrusts(apiBase: string): Promise<Trust[]> {
  const res = await fetch(`${apiBase}/trusts`);
  if (!res.ok) throw new Error(`Failed to fetch trusts (${res.status})`);
  return res.json();
}

export async function createTrust(apiBase: string, code: string, name: string): Promise<Trust> {
  const res = await fetch(`${apiBase}/trusts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, name }),
  });
  if (!res.ok) throw new Error(`Failed to create trust (${res.status})`);
  return res.json();
}

export async function fetchPeers(apiBase: string, trustId: string): Promise<PeerNode[]> {
  const res = await fetch(`${apiBase}/peers?trust_id=${encodeURIComponent(trustId)}`);
  if (!res.ok) throw new Error(`Failed to fetch peers (${res.status})`);
  return res.json();
}

export async function fetchDocuments(apiBase: string, trustId: string): Promise<DocumentManifest[]> {
  const res = await fetch(`${apiBase}/documents?trust_id=${encodeURIComponent(trustId)}`);
  if (!res.ok) throw new Error(`Failed to fetch documents (${res.status})`);
  return res.json();
}

export async function registerLocalPeer(apiBase: string, peerBase: string, trustId: string): Promise<PeerNode> {
  const stRes = await fetch(`${peerBase}/local/status`);
  if (!stRes.ok) throw new Error("Local Peer Agent unreachable");
  const st: LocalPeerStatus = await stRes.json();

  const hbRes = await fetch(`${apiBase}/peers/heartbeat`, {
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
  if (!hbRes.ok) throw new Error(`Peer registration failed (${hbRes.status})`);
  return hbRes.json();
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
    [key: string]: unknown;
  };
}

export interface TrustBill {
  id: string;
  trust_id: string;
  bill_number: string;
  vendor_name: string;
  description: string;
  status: string;
  subtotal_amount: number;
  total_gst_amount: number;
  tds_amount: number;
  net_payable_amount: number;
  verification_seal?: string | null;
  superwiser_synced: boolean;
  document_sha256?: string | null;
  created_at: string;
}

export async function requestTransferToken(apiBase: string, documentId: string): Promise<TransferTokenResponse> {
  const res = await fetch(`${apiBase}/documents/${encodeURIComponent(documentId)}/transfer-token`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Failed to issue transfer token (${res.status})`);
  return res.json();
}

export async function fetchInventory(apiBase: string, trustId: string): Promise<InventoryItem[]> {
  const res = await fetch(`${apiBase}/trusts/${encodeURIComponent(trustId)}/inventory`);
  if (!res.ok) throw new Error(`Failed to fetch inventory (${res.status})`);
  return res.json();
}

export async function upsertInventoryItem(
  apiBase: string,
  trustId: string,
  item: {
    sku: string;
    name: string;
    category: string;
    current_stock: number;
    min_reorder_level: number;
    unit_cost: number;
  }
): Promise<InventoryItem> {
  const res = await fetch(`${apiBase}/trusts/${encodeURIComponent(trustId)}/inventory`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(item),
  });
  if (!res.ok) throw new Error(`Failed to save inventory item (${res.status})`);
  return res.json();
}

export async function solveInventoryReorder(apiBase: string, trustId: string): Promise<ReorderSolveResponse> {
  const res = await fetch(`${apiBase}/trusts/${encodeURIComponent(trustId)}/inventory/solve-reorder`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Failed to solve reorder (${res.status})`);
  return res.json();
}

export async function fetchBills(apiBase: string, trustId: string): Promise<TrustBill[]> {
  const res = await fetch(`${apiBase}/trusts/${encodeURIComponent(trustId)}/bills`);
  if (!res.ok) throw new Error(`Failed to fetch bills (${res.status})`);
  return res.json();
}

export async function createTrustBill(
  apiBase: string,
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
  const res = await fetch(`${apiBase}/trusts/${encodeURIComponent(trustId)}/bills`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(bill),
  });
  if (!res.ok) throw new Error(`Failed to create bill (${res.status})`);
  return res.json();
}

export async function updateBillStatus(
  apiBase: string,
  billId: string,
  status: "PENDING" | "APPROVED" | "PAID"
): Promise<TrustBill> {
  const res = await fetch(`${apiBase}/bills/${encodeURIComponent(billId)}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error(`Failed to update bill status (${res.status})`);
  return res.json();
}

