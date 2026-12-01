# TrustWise 🏛️🔐

> **Zero-Cloud Trust Management ERP & Local Wi-Fi P2P Document Mesh**  
> Part of the **SuperWiser** Institutional Infrastructure Family (alongside **ClassWise**)

**TrustWise** is built specifically for Charitable & Educational Trusts that **refuse to upload sensitive trust deeds, audit reports, FCRA filings, or donor records to AWS S3 or any external cloud storage**.

---

## 🎯 Core Principle: "Keep the DB, Never Upload the Files Out"

| Layer | Where It Lives | What It Stores |
| :--- | :--- | :--- |
| **TrustWise Database** | Trust's DB (SQLite / PostgreSQL) | Trust profiles, 12A/80G/FCRA compliance records, 80G donor receipts, **File Metadata Manifests** (title, SHA-256 hash, size, category), and **Live Peer Node Directory** (which PC holds which file). **Zero file bytes in DB or cloud.** |
| **TrustWise Peer Agent** | Every Trust PC (Accountant, Trustee, Auditor) | Stores actual uploaded files **only on that PC's local disk** (`./vault`), announces file availability over the **office Wi-Fi LAN**, and serves files **directly PC-to-PC over Wi-Fi** when another authorized user wants to view or download them. |
| **TrustWise Web UI** | Browser on any Trust PC | Displays all trust compliance records and every document across the Trust. Shows which PC on Wi-Fi currently holds each file (`🟢 Online on Wi-Fi`) and streams/pulls files directly over the local network. |

---

## 🔄 How One Guy Knows About the Other Guy's Upload (Over Wi-Fi)

1. **Upload on PC A (e.g., Accountant's PC)**:
   - Accountant drops `FY25-26_Audit_Report.pdf` into TrustWise.
   - The local **Peer Agent** on PC A saves the file **only** to PC A's local vault (`vault/<sha256>`), computes its `SHA-256` hash, and:
     - Registers the **metadata manifest** (no file bytes!) with the TrustWise DB.
     - Broadcasts a **Wi-Fi LAN UDP Beacon** (`255.255.255.255:47777`) announcing its LAN IP (`192.168.1.42:8765`) and available file hashes.
2. **Discovery & Viewing on PC B (e.g., Trustee's PC)**:
   - Trustee opens TrustWise UI and immediately sees `FY25-26_Audit_Report.pdf` listed in the document registry with badge `🟢 Accountant-PC (192.168.1.42)`.
   - Trustee clicks **View / Pull over Wi-Fi**.
   - TrustWise Backend issues a short-lived **HMAC-SHA256 Peer Transfer Token**.
   - PC B's browser/Peer Agent fetches the file **directly from `http://192.168.1.42:8765/p2p/files/<sha256>` over local Wi-Fi** — zero cloud traffic.
   - PC B verifies the `SHA-256` hash against the DB manifest and caches a replica locally, announcing to the TrustWise DB that **both PC A and PC B** now hold the file!

---

## 📁 Project Structure

```text
d:\TrustWise\
├── backend/              # TrustWise Metadata DB & API (FastAPI + SQLAlchemy)
│   ├── app/
│   │   ├── core/         # Config, DB, HMAC peer transfer security
│   │   ├── models/       # Trust, ComplianceRecord, PeerNode, DocumentManifest, DocumentReplica
│   │   ├── schemas/      # Pydantic v2 schemas
│   │   └── api/v1/       # Trusts, Peers, Documents & Transfer Token endpoints
│   └── tests/            # Automated Pytest suite
├── peer_agent/           # Local PC File Vault + Wi-Fi UDP Beacon + P2P HTTP Server
│   ├── agent.py          # FastAPI peer server + UDP LAN discovery listener/broadcaster
│   └── tests/            # Automated P2P transfer & SHA-256 verification tests
├── frontend/             # Next.js 16 + Tailwind CSS TrustWise Dashboard (planned/scaffolded)
└── docs/
    └── ARCHITECTURE.md   # Deep-dive into Wi-Fi P2P protocol & SuperWiser integration
```

---

## 🚀 Quickstart (Local Development)

### 1. Start the TrustWise Backend (Metadata DB & API)
```powershell
cd d:\TrustWise\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload
```
Swagger UI: `http://127.0.0.1:8002/docs`

### 2. Start a Local Peer Agent (on each Trust PC)
```powershell
cd d:\TrustWise\peer_agent
$env:PEER_NODE_NAME="Accountant-PC"
$env:PEER_PORT="8765"
$env:TRUSTWISE_API_URL="http://127.0.0.1:8002"
uvicorn agent:app --host 0.0.0.0 --port 8765
```

### 3. Run Automated Tests
```powershell
cd d:\TrustWise\backend
pytest

cd d:\TrustWise\peer_agent
pytest
```

