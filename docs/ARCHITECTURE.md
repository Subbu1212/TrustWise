# TrustWise Architecture: Zero-Cloud Local-First Trust ERP & Wi-Fi File Mesh

## 1. Relationship to the SuperWiser Family

| Product | Target Vertical | File Storage Model | Shared SuperWiser Engines |
| :--- | :--- | :--- | :--- |
| **ClassWise** | K-12 Schools | Cloud / Institutional Storage | Financial Audit, HRMIS, APAAR, Exams |
| **TrustWise** | Charitable & Educational Trusts | **Zero-Cloud Local PC Vault + Wi-Fi P2P Mesh** | Financial Audit (Section 11/12A 85% utilization), Inventory & Asset Depreciation, HRMIS |

TrustWise keeps its own relational database (Trusts, Trustees, Donors, 12A/80G/FCRA Compliance, Document Manifests, Peer Directory) and **never** uploads document binaries to AWS S3 or any external object store.

---

## 2. Wi-Fi LAN File Discovery & P2P Transfer Protocol

### Step 1: Local Upload & Hashing (Zero Cloud Egress)
- User uploads a file via the TrustWise UI to their **own local Peer Agent** (`http://localhost:8765/local/upload`).
- The Peer Agent:
  1. Streams the file to local disk (`./vault/<sha256>`).
  2. Computes `sha256_hash` and `file_size`.
  3. Sends **only metadata** (`title`, `category`, `original_filename`, `mime_type`, `file_size`, `sha256_hash`, `node_id`) to `POST /api/v1/documents` on the TrustWise Backend.
  4. Emits a **UDP Broadcast Beacon** on port `47777` containing `{ node_id, node_name, trust_code, lan_ip, port, available_hashes }`.

### Step 2: How Other PCs Know About the Upload
Two redundant discovery paths ensure every PC on the office Wi-Fi sees the new file immediately:
1. **TrustWise DB Manifest**: Any PC querying `GET /api/v1/documents?trust_id=...` sees the new document, along with all `replicas` (each holding `node_name`, `lan_ip`, `port`, `is_online`).
2. **Direct Wi-Fi UDP Beacon**: Peer Agents listening on UDP `47777` maintain an in-memory `lan_peers` table of every Trust PC currently on the same Wi-Fi subnet, even if the central server is temporarily offline.

### Step 3: Direct Wi-Fi P2P Transfer & Verification
When PC B wants to view or download a document held by PC A:
1. PC B requests a short-lived **HMAC-SHA256 Transfer Token** from `POST /api/v1/documents/{doc_id}/transfer-token`.
2. PC B fetches the file directly over local Wi-Fi:
   `GET http://<PC_A_LAN_IP>:8765/p2p/files/{sha256}?token=<hmac_token>`
3. PC B streams the response, computes `SHA-256` on the fly, and verifies it matches `DocumentManifest.sha256_hash`.
4. PC B saves a local replica in its own `./vault/{sha256}` and notifies the TrustWise DB (`POST /api/v1/documents/{doc_id}/replicas`) so the file now has **2+ redundant copies** across the office Wi-Fi!

---

## 3. Security Guarantees
- **Zero Cloud File Exposure**: File bytes never leave the office LAN.
- **Tamper-Evident Integrity**: Every file is content-addressed by `SHA-256`; any modified byte on the network is rejected.
- **Short-Lived Peer Tokens**: `GET /p2p/files/{sha256}` requires a valid HMAC-SHA256 token bound to `(sha256, trust_id, expiry)` signed with the shared Trust Mesh Secret.
- **No Unauthenticated LAN Scraping**: Random devices on the Wi-Fi without a valid TrustWise session cannot pull files from a Peer Agent.

