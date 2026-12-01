"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Download,
  HardDrive,
  Laptop,
  Package,
  Plus,
  Receipt,
  RefreshCw,
  ShieldCheck,
  Upload,
  Wifi,
} from "lucide-react";
import {
  createTrust,
  createTrustBill,
  DocumentManifest,
  fetchBills,
  fetchDocuments,
  fetchInventory,
  fetchPeers,
  fetchTrusts,
  InventoryItem,
  PeerNode,
  registerLocalPeer,
  ReorderAlert,
  requestTransferToken,
  solveInventoryReorder,
  Trust,
  TrustBill,
  updateBillStatus,
  upsertInventoryItem,
} from "@/lib/trustwiseApi";

export default function TrustMeshDashboard() {
  const [apiBase, setApiBase] = useState("http://127.0.0.1:8002/api/v1");
  const [peerBase, setPeerBase] = useState("http://127.0.0.1:8765");
  const [trusts, setTrusts] = useState<Trust[]>([]);
  const [selectedTrustId, setSelectedTrustId] = useState<string>("");
  const [peers, setPeers] = useState<PeerNode[]>([]);
  const [documents, setDocuments] = useState<DocumentManifest[]>([]);
  const [myPeerNodeId, setMyPeerNodeId] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>("");

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("AUDIT_REPORT");
  const [uploadedBy, setUploadedBy] = useState("Accountant");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  const [activeTab, setActiveTab] = useState<"mesh" | "inventory" | "bills">("mesh");
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [reorderAlerts, setReorderAlerts] = useState<ReorderAlert[]>([]);
  const [bills, setBills] = useState<TrustBill[]>([]);

  const [sku, setSku] = useState("");
  const [itemName, setItemName] = useState("");
  const [stockQty, setStockQty] = useState("5");
  const [reorderLevel, setReorderLevel] = useState("10");
  const [unitCost, setUnitCost] = useState("250");

  const [vendorName, setVendorName] = useState("");
  const [billDesc, setBillDesc] = useState("");
  const [billQty, setBillQty] = useState("1");
  const [billPrice, setBillPrice] = useState("1000");
  const [gstRate, setGstRate] = useState("18");
  const [tdsRate, setTdsRate] = useState("2");

  const cleanApi = apiBase.replace(/\/$/, "");
  const cleanPeer = peerBase.replace(/\/$/, "");

  const refreshMesh = useCallback(
    async (trustId: string) => {
      if (!trustId) return;
      const [p, d, inv, bl] = await Promise.all([
        fetchPeers(cleanApi, trustId),
        fetchDocuments(cleanApi, trustId),
        fetchInventory(cleanApi, trustId),
        fetchBills(cleanApi, trustId),
      ]);
      setPeers(p);
      setDocuments(d);
      setInventory(inv);
      setBills(bl);
    },
    [cleanApi]
  );

  const loadTrustList = useCallback(async () => {
    try {
      const list = await fetchTrusts(cleanApi);
      setTrusts(list);
      if (list.length > 0) {
        const target = selectedTrustId && list.some((t) => t.id === selectedTrustId) ? selectedTrustId : list[0].id;
        setSelectedTrustId(target);
        await refreshMesh(target);
      }
    } catch {
      setStatusMessage("Start TrustWise API (port 8002) and Local Peer Agent (port 8765) to connect.");
    }
  }, [cleanApi, refreshMesh, selectedTrustId]);

  useEffect(() => {
    void loadTrustList();
  }, [loadTrustList]);

  async function handleCreateDemoTrust() {
    setBusy(true);
    try {
      const code = `TRUST-${Math.floor(100 + Math.random() * 900)}`;
      const created = await createTrust(cleanApi, code, `Seva Educational Trust (${code})`);
      setSelectedTrustId(created.id);
      setStatusMessage(`Created Trust ${created.code}`);
      await loadTrustList();
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to create trust");
    } finally {
      setBusy(false);
    }
  }

  async function handleRegisterPc(): Promise<string | null> {
    if (!selectedTrustId) {
      setStatusMessage("Create or select a Trust first.");
      return null;
    }
    setBusy(true);
    try {
      const peer = await registerLocalPeer(cleanApi, cleanPeer, selectedTrustId);
      setMyPeerNodeId(peer.id);
      setStatusMessage(`Registered ${peer.node_name} (${peer.lan_ip}:${peer.port}) on Wi-Fi`);
      await refreshMesh(selectedTrustId);
      return peer.id;
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to register PC");
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function handleLocalUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile || !selectedTrustId) {
      setStatusMessage("Select a Trust and a file first.");
      return;
    }
    setBusy(true);
    try {
      const peerId = myPeerNodeId ?? (await handleRegisterPc());
      if (!peerId) return;

      const fd = new FormData();
      fd.append("file", selectedFile);
      fd.append("title", title || selectedFile.name);
      fd.append("category", category);
      fd.append("uploaded_by", uploadedBy);
      fd.append("trust_id", selectedTrustId);
      fd.append("peer_node_id", peerId);

      const res = await fetch(`${cleanPeer}/local/upload`, { method: "POST", body: fd });
      if (!res.ok) throw new Error(`Local upload failed (${res.status})`);
      const data = await res.json();
      setStatusMessage(`Saved to local PC vault (${String(data.sha256_hash).slice(0, 12)}...) & announced on Wi-Fi`);
      setTitle("");
      setSelectedFile(null);
      await refreshMesh(selectedTrustId);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleFetchOverWifi(docId: string) {
    try {
      const tok = await requestTransferToken(cleanApi, docId);
      if (tok.online_peer_urls.length === 0) {
        setStatusMessage("No peer holding this file is currently online on Wi-Fi.");
        return;
      }
      window.open(tok.online_peer_urls[0], "_blank", "noopener,noreferrer");
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to fetch over Wi-Fi");
    }
  }

  async function handleAddInventory(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTrustId || !sku || !itemName) return;
    setBusy(true);
    try {
      await upsertInventoryItem(cleanApi, selectedTrustId, {
        sku,
        name: itemName,
        category: "GENERAL",
        current_stock: Number(stockQty),
        min_reorder_level: Number(reorderLevel),
        unit_cost: Number(unitCost),
      });
      setSku("");
      setItemName("");
      setStatusMessage("Inventory item saved to TrustWise DB.");
      await refreshMesh(selectedTrustId);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to save inventory item");
    } finally {
      setBusy(false);
    }
  }

  async function handleSolveReorder() {
    if (!selectedTrustId) return;
    setBusy(true);
    try {
      const res = await solveInventoryReorder(cleanApi, selectedTrustId);
      setReorderAlerts(res.result.reorder_alerts ?? []);
      setStatusMessage(
        `Reorder check complete (${res.superwiser_synced ? "via SuperWiser API" : "local fallback"}): ${
          (res.result.reorder_alerts ?? []).length
        } alert(s)`
      );
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Reorder check failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateBill(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTrustId || !vendorName || !billDesc) return;
    setBusy(true);
    try {
      const bill = await createTrustBill(cleanApi, selectedTrustId, {
        vendor_name: vendorName,
        description: billDesc,
        quantity: Number(billQty),
        unit_price: Number(billPrice),
        gst_rate_percent: Number(gstRate),
        tds_rate_percent: Number(tdsRate),
      });
      setVendorName("");
      setBillDesc("");
      setStatusMessage(
        `Bill ${bill.bill_number} saved (${bill.superwiser_synced ? "GST/TDS & HMAC Seal via SuperWiser" : "local calc"})`
      );
      await refreshMesh(selectedTrustId);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to create bill");
    } finally {
      setBusy(false);
    }
  }

  async function handleBillStatus(billId: string, status: "PENDING" | "APPROVED" | "PAID") {
    try {
      await updateBillStatus(cleanApi, billId, status);
      await refreshMesh(selectedTrustId);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : "Failed to update bill status");
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-8">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            TrustWise &mdash; SuperWiser Family
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Zero-Cloud Storage: Files stay on Trust PCs &amp; travel directly over local Wi-Fi
          </p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-400">
          <ShieldCheck className="h-4 w-4" />
          Zero AWS / Cloud Egress
        </span>
      </header>

      {statusMessage && (
        <div className="mb-6 rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-sm text-sky-200">
          {statusMessage}
        </div>
      )}

      <div className="mb-6 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setActiveTab("mesh")}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold ${
            activeTab === "mesh" ? "bg-sky-600 text-white" : "border border-slate-800 bg-slate-900 text-slate-300"
          }`}
        >
          <Wifi className="h-4 w-4" /> Wi-Fi Document Mesh
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("inventory")}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold ${
            activeTab === "inventory" ? "bg-sky-600 text-white" : "border border-slate-800 bg-slate-900 text-slate-300"
          }`}
        >
          <Package className="h-4 w-4" /> Inventory (SuperWiser)
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("bills")}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold ${
            activeTab === "bills" ? "bg-sky-600 text-white" : "border border-slate-800 bg-slate-900 text-slate-300"
          }`}
        >
          <Receipt className="h-4 w-4" /> Bill Tracking (SuperWiser)
        </button>
      </div>

      {activeTab === "mesh" && (
        <>

      <div className="mb-6 grid grid-cols-1 gap-5 md:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-sky-400">
            <Wifi className="h-4 w-4" /> 1. Connection &amp; Trust Setup
          </h2>
          <div className="space-y-3 text-sm">
            <div>
              <label className="mb-1 block text-xs text-slate-400">TrustWise DB API URL</label>
              <input
                value={apiBase}
                onChange={(e) => setApiBase(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">My Local Peer Agent URL (this PC)</label>
              <input
                value={peerBase}
                onChange={(e) => setPeerBase(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Select Trust</label>
              <select
                value={selectedTrustId}
                onChange={(e) => {
                  setSelectedTrustId(e.target.value);
                  void refreshMesh(e.target.value);
                }}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              >
                {trusts.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.code} &mdash; {t.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap gap-2 pt-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleCreateDemoTrust()}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <Plus className="h-4 w-4" /> Create Demo Trust
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleRegisterPc()}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 font-semibold text-slate-100 hover:bg-slate-700 disabled:opacity-50"
              >
                <Laptop className="h-4 w-4" /> Register This PC
              </button>
              <button
                type="button"
                onClick={() => void refreshMesh(selectedTrustId)}
                className="inline-flex items-center justify-center rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-slate-200 hover:bg-slate-700"
                title="Refresh Mesh"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-sky-400">
            <HardDrive className="h-4 w-4" /> 2. Upload File (Stays on This PC Only)
          </h2>
          <form onSubmit={(e) => void handleLocalUpload(e)} className="space-y-3 text-sm">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Document Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., FY 2025-26 Audit Report (Form 10B)"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
                >
                  <option value="TRUST_DEED">Trust Deed</option>
                  <option value="AUDIT_REPORT">Audit Report (10B)</option>
                  <option value="FCRA_FILING">FCRA Filing</option>
                  <option value="DONOR_RECEIPT">80G Donor Receipt</option>
                  <option value="MINUTES">Trustee Minutes</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Uploaded By</label>
                <input
                  value={uploadedBy}
                  onChange={(e) => setUploadedBy(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Select File</label>
              <input
                type="file"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-200"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <Upload className="h-4 w-4" /> Save to Local PC &amp; Announce on Wi-Fi
            </button>
          </form>
        </section>
      </div>

      <section className="mb-6 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-base font-semibold text-sky-400">3. Online Trust PCs on Office Wi-Fi</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs text-slate-400">
              <tr>
                <th className="py-2 pr-4">PC Name</th>
                <th className="py-2 pr-4">LAN IP : Port</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2">Last Heartbeat</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {peers.map((p) => (
                <tr key={p.id}>
                  <td className="py-2.5 pr-4 font-medium">{p.node_name}</td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-400">
                    {p.lan_ip}:{p.port}
                  </td>
                  <td className={`py-2.5 pr-4 font-semibold ${p.is_online ? "text-emerald-400" : "text-amber-400"}`}>
                    {p.is_online ? "Online on Wi-Fi" : "Offline"}
                  </td>
                  <td className="py-2.5 font-mono text-xs text-slate-400">
                    {new Date(p.last_seen_at).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-base font-semibold text-sky-400">
          4. Trust Document Registry (Metadata in DB, Files on Wi-Fi Peers)
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs text-slate-400">
              <tr>
                <th className="py-2 pr-4">Document</th>
                <th className="py-2 pr-4">Category</th>
                <th className="py-2 pr-4">SHA-256</th>
                <th className="py-2 pr-4">Held By (Wi-Fi Peers)</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {documents.map((d) => (
                <tr key={d.id}>
                  <td className="py-2.5 pr-4">
                    <div className="font-semibold text-slate-100">{d.title}</div>
                    <div className="font-mono text-xs text-slate-400">
                      {d.original_filename} ({d.file_size} B)
                    </div>
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-slate-300">{d.category}</td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-400">{d.sha256_hash.slice(0, 14)}...</td>
                  <td className="py-2.5 pr-4 text-xs">
                    {d.replicas.map((r) => (
                      <span
                        key={r.peer_node_id}
                        className={`mr-2 inline-block font-semibold ${
                          r.is_online ? "text-emerald-400" : "text-amber-400"
                        }`}
                      >
                        {r.node_name} ({r.lan_ip})
                      </span>
                    ))}
                  </td>
                  <td className="py-2.5">
                    <button
                      type="button"
                      onClick={() => void handleFetchOverWifi(d.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
                    >
                      <Download className="h-3.5 w-3.5" /> Fetch over Wi-Fi
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
        </>
      )}

      {activeTab === "inventory" && (
        <div className="space-y-6">
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-sky-400">
              <Package className="h-4 w-4" /> Trust Inventory Management (Powered by SuperWiser Inventory API)
            </h2>
            <form onSubmit={(e) => void handleAddInventory(e)} className="grid grid-cols-1 gap-3 text-sm md:grid-cols-5">
              <input
                value={sku}
                onChange={(e) => setSku(e.target.value)}
                placeholder="SKU (e.g. MED-01)"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={itemName}
                onChange={(e) => setItemName(e.target.value)}
                placeholder="Item Name"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={stockQty}
                onChange={(e) => setStockQty(e.target.value)}
                type="number"
                placeholder="Stock"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={reorderLevel}
                onChange={(e) => setReorderLevel(e.target.value)}
                type="number"
                placeholder="Min Reorder"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-500"
              >
                + Save Item
              </button>
            </form>
            <div className="mt-4 flex justify-end">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSolveReorder()}
                className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs font-semibold text-amber-300 hover:bg-amber-500/20"
              >
                Run SuperWiser Reorder Check
              </button>
            </div>
            {reorderAlerts.length > 0 && (
              <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                <strong>Reorder Alerts:</strong>{" "}
                {reorderAlerts.map((a) => `${a.name} (${a.current_stock}/${a.min_reorder_level})`).join(", ")}
              </div>
            )}
            <table className="mt-4 w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs text-slate-400">
                <tr>
                  <th className="py-2 pr-4">SKU</th>
                  <th className="py-2 pr-4">Item</th>
                  <th className="py-2 pr-4">Stock</th>
                  <th className="py-2">Min Reorder</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {inventory.map((it) => (
                  <tr key={it.id}>
                    <td className="py-2 pr-4 font-mono text-xs">{it.sku}</td>
                    <td className="py-2 pr-4 font-medium">{it.name}</td>
                    <td className="py-2 pr-4">{it.current_stock}</td>
                    <td className="py-2">{it.min_reorder_level}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}

      {activeTab === "bills" && (
        <div className="space-y-6">
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-sky-400">
              <Receipt className="h-4 w-4" /> Trust Bill Tracking (GST, TDS &amp; HMAC Seal via SuperWiser)
            </h2>
            <form onSubmit={(e) => void handleCreateBill(e)} className="grid grid-cols-1 gap-3 text-sm md:grid-cols-6">
              <input
                value={vendorName}
                onChange={(e) => setVendorName(e.target.value)}
                placeholder="Vendor Name"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={billDesc}
                onChange={(e) => setBillDesc(e.target.value)}
                placeholder="Description"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={billQty}
                onChange={(e) => setBillQty(e.target.value)}
                type="number"
                placeholder="Qty"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={billPrice}
                onChange={(e) => setBillPrice(e.target.value)}
                type="number"
                placeholder="Unit Price"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <input
                value={gstRate}
                onChange={(e) => setGstRate(e.target.value)}
                type="number"
                placeholder="GST %"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-sky-600 px-4 py-2 font-semibold text-white hover:bg-sky-500"
              >
                + Log Bill
              </button>
            </form>
            <table className="mt-4 w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Bill #</th>
                  <th className="py-2 pr-4">Vendor</th>
                  <th className="py-2 pr-4">Net Payable</th>
                  <th className="py-2 pr-4">SuperWiser Seal</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {bills.map((b) => (
                  <tr key={b.id}>
                    <td className="py-2 pr-4 font-mono text-xs">{b.bill_number}</td>
                    <td className="py-2 pr-4">
                      <div className="font-medium">{b.vendor_name}</div>
                      <div className="text-xs text-slate-400">{b.description}</div>
                    </td>
                    <td className="py-2 pr-4 font-semibold">
                      ₹{b.net_payable_amount.toFixed(2)}{" "}
                      <span className="text-xs text-slate-400">(GST ₹{b.total_gst_amount.toFixed(2)})</span>
                    </td>
                    <td className="py-2 pr-4 font-mono text-xs text-slate-400">
                      {b.superwiser_synced ? "Sealed (SuperWiser)" : "Local Calc"}
                    </td>
                    <td className="py-2">
                      <select
                        value={b.status}
                        onChange={(e) =>
                          void handleBillStatus(b.id, e.target.value as "PENDING" | "APPROVED" | "PAID")
                        }
                        className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
                      >
                        <option value="PENDING">PENDING</option>
                        <option value="APPROVED">APPROVED</option>
                        <option value="PAID">PAID</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </main>
  );
}

