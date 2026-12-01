"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, HardDrive, Laptop, Plus, RefreshCw, ShieldCheck, Upload, Wifi } from "lucide-react";
import {
  createTrust,
  DocumentManifest,
  fetchDocuments,
  fetchPeers,
  fetchTrusts,
  PeerNode,
  registerLocalPeer,
  requestTransferToken,
  Trust,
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

  const cleanApi = apiBase.replace(/\/$/, "");
  const cleanPeer = peerBase.replace(/\/$/, "");

  const refreshMesh = useCallback(
    async (trustId: string) => {
      if (!trustId) return;
      const [p, d] = await Promise.all([fetchPeers(cleanApi, trustId), fetchDocuments(cleanApi, trustId)]);
      setPeers(p);
      setDocuments(d);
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
    </main>
  );
}

