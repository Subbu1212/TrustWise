"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BedDouble,
  BookOpen,
  Briefcase,
  Building2,
  ClipboardCheck,
  Download,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Plus,
  Receipt,
  RefreshCw,
  Shield,
  Upload,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import {
  allocateRoom,
  AuditLog,
  AuthSession,
  ComplianceRecord,
  createBuilding,
  createCompliance,
  createEmployee,
  createJournalEntry,
  createRoom,
  createTrustBill,
  createUser,
  DashboardSummary,
  DocumentManifest,
  fetchAuditLogs,
  fetchBills,
  fetchBuildings,
  fetchCompliance,
  fetchDashboardSummary,
  fetchDocuments,
  fetchEmployees,
  fetchInventory,
  fetchJournalEntries,
  fetchPeers,
  fetchRooms,
  fetchRoomsSummary,
  fetchUsers,
  InventoryItem,
  JournalEntry,
  JournalLine,
  logout,
  PeerNode,
  ReorderAlert,
  requestTransferToken,
  RoomOccupancySummary,
  solveInventoryReorder,
  toggleUserStatus,
  TrustBill,
  TrustBuilding,
  TrustEmployee,
  TrustRoom,
  TrustUser,
  updateBillStatus,
  uploadDocumentLocally,
  upsertInventoryItem,
  UserRole,
} from "@/lib/trustwiseApi";

type NavSection =
  | "dashboard"
  | "documents"
  | "bills"
  | "journal"
  | "inventory"
  | "employees"
  | "rooms"
  | "compliance"
  | "users"
  | "audit";

interface TrustErpShellProps {
  session: AuthSession;
  onLogout: () => void;
}

export default function TrustErpShell({ session, onLogout }: TrustErpShellProps) {
  const { token, user, trust } = session;
  const isAdmin = user.role === "TRUST_ADMIN";

  const [section, setSection] = useState<NavSection>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [documents, setDocuments] = useState<DocumentManifest[]>([]);
  const [peers, setPeers] = useState<PeerNode[]>([]);
  const [bills, setBills] = useState<TrustBill[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [reorderAlerts, setReorderAlerts] = useState<ReorderAlert[]>([]);
  const [compliance, setCompliance] = useState<ComplianceRecord[]>([]);
  const [users, setUsers] = useState<TrustUser[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [auditActorFilter, setAuditActorFilter] = useState<string>("");

  const [employees, setEmployees] = useState<TrustEmployee[]>([]);
  const [buildings, setBuildings] = useState<TrustBuilding[]>([]);
  const [rooms, setRooms] = useState<TrustRoom[]>([]);
  const [roomSummary, setRoomSummary] = useState<RoomOccupancySummary | null>(null);

  const [empCode, setEmpCode] = useState("");
  const [empName, setEmpName] = useState("");
  const [empDesig, setEmpDesig] = useState("Staff");
  const [empPan, setEmpPan] = useState("");
  const [empGross, setEmpGross] = useState("25000");

  const [bldgCode, setBldgCode] = useState("");
  const [bldgName, setBldgName] = useState("");
  const [roomBldgId, setRoomBldgId] = useState("");
  const [roomNumber, setRoomNumber] = useState("");
  const [roomCap, setRoomCap] = useState("2");
  const [allocGuest, setAllocGuest] = useState("");

  const [journalEntries, setJournalEntries] = useState<JournalEntry[]>([]);
  const [jeDate, setJeDate] = useState("2026-12-02");
  const [jeNarration, setJeNarration] = useState("");
  const [jeRef, setJeRef] = useState("");
  const [jeLines, setJeLines] = useState<JournalLine[]>([
    { account_name: "Bank - SBI", account_type: "ASSET", debit: 0, credit: 0 },
    { account_name: "Donation Income (80G)", account_type: "INCOME", debit: 0, credit: 0 },
  ]);

  const [toast, setToast] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  // Document upload form
  const [docTitle, setDocTitle] = useState("");
  const [docCategory, setDocCategory] = useState("AUDIT_REPORT");
  const [docFile, setDocFile] = useState<File | null>(null);

  // Bill form
  const [vendorName, setVendorName] = useState("");
  const [billDesc, setBillDesc] = useState("");
  const [billQty, setBillQty] = useState("1");
  const [billPrice, setBillPrice] = useState("");
  const [gstRate, setGstRate] = useState("18");
  const [tdsRate, setTdsRate] = useState("2");

  // Inventory form
  const [sku, setSku] = useState("");
  const [itemName, setItemName] = useState("");
  const [stockQty, setStockQty] = useState("10");
  const [reorderLevel, setReorderLevel] = useState("5");
  const [unitCost, setUnitCost] = useState("250");

  // Compliance form
  const [fiscalYear, setFiscalYear] = useState("2025-26");
  const [filingType, setFilingType] = useState("AUDIT_10B");
  const [filingStatus, setFilingStatus] = useState("PENDING");
  const [filingNotes, setFilingNotes] = useState("");

  // Add User form
  const [newFullName, setNewFullName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("ACCOUNTANT");

  const notify = (type: "ok" | "err", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 5000);
  };

  const refreshAll = useCallback(async () => {
    try {
      const [sum, docs, prs, bls, inv, comp, usrs, logs, emps, bldgs, rms, rsum, jes] = await Promise.all([
        fetchDashboardSummary(token),
        fetchDocuments(trust.id),
        fetchPeers(trust.id),
        fetchBills(trust.id),
        fetchInventory(trust.id),
        fetchCompliance(trust.id),
        fetchUsers(token),
        fetchAuditLogs(token, auditActorFilter || undefined),
        fetchEmployees(trust.id),
        fetchBuildings(trust.id),
        fetchRooms(trust.id),
        fetchRoomsSummary(trust.id),
        fetchJournalEntries(trust.id),
      ]);
      setSummary(sum);
      setDocuments(docs);
      setPeers(prs);
      setBills(bls);
      setInventory(inv);
      setCompliance(comp);
      setUsers(usrs);
      setAuditLogs(logs);
      setEmployees(emps);
      setBuildings(bldgs);
      setRooms(rms);
      setRoomSummary(rsum.summary);
      setJournalEntries(jes);
      if (bldgs.length > 0 && !roomBldgId) setRoomBldgId(bldgs[0].id);
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to refresh data");
    }
  }, [token, trust.id, auditActorFilter, roomBldgId]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  async function handleSignOut() {
    await logout(token);
    onLogout();
  }

  async function handleUploadDoc(e: React.FormEvent) {
    e.preventDefault();
    if (!docFile) return notify("err", "Please select a file to upload.");
    setBusy(true);
    try {
      await uploadDocumentLocally(token, trust.id, user.full_name, docFile, docTitle || docFile.name, docCategory);
      setDocTitle("");
      setDocFile(null);
      notify("ok", "Document saved to this workstation and shared with your office network.");
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadDoc(docId: string) {
    try {
      const tok = await requestTransferToken(documentIdOr(docId));
      if (tok.online_peer_urls.length === 0) {
        notify("err", "The workstation holding this file is currently offline.");
        return;
      }
      window.open(tok.online_peer_urls[0], "_blank", "noopener,noreferrer");
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Download failed");
    }
  }

  function documentIdOr(id: string) {
    return id;
  }

  async function handleAddBill(e: React.FormEvent) {
    e.preventDefault();
    if (!vendorName || !billDesc || !billPrice) return;
    setBusy(true);
    try {
      const created = await createTrustBill(token, trust.id, {
        vendor_name: vendorName,
        description: billDesc,
        quantity: Number(billQty),
        unit_price: Number(billPrice),
        gst_rate_percent: Number(gstRate),
        tds_rate_percent: Number(tdsRate),
      });
      setVendorName("");
      setBillDesc("");
      setBillPrice("");
      notify("ok", `Bill ${created.bill_number} recorded (Net ₹${created.net_payable_amount.toFixed(2)}).`);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to log bill");
    } finally {
      setBusy(false);
    }
  }

  async function handleBillStatusChange(billId: string, status: "PENDING" | "APPROVED" | "PAID") {
    try {
      await updateBillStatus(token, billId, status);
      notify("ok", `Bill marked as ${status}.`);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to update bill status");
    }
  }

  async function handleAddInventory(e: React.FormEvent) {
    e.preventDefault();
    if (!sku || !itemName) return;
    setBusy(true);
    try {
      await upsertInventoryItem(token, trust.id, {
        sku,
        name: itemName,
        category: "GENERAL",
        current_stock: Number(stockQty),
        min_reorder_level: Number(reorderLevel),
        unit_cost: Number(unitCost),
      });
      setSku("");
      setItemName("");
      notify("ok", "Inventory item saved.");
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to save inventory item");
    } finally {
      setBusy(false);
    }
  }

  async function handleCheckReorder() {
    setBusy(true);
    try {
      const res = await solveInventoryReorder(trust.id);
      setReorderAlerts(res.result.reorder_alerts ?? []);
      notify("ok", `Stock health checked: ${(res.result.reorder_alerts ?? []).length} reorder alert(s).`);
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Stock check failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCompliance(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await createCompliance(token, trust.id, {
        fiscal_year: fiscalYear,
        filing_type: filingType,
        status: filingStatus,
        notes: filingNotes || undefined,
      });
      setFilingNotes("");
      notify("ok", "Compliance record added.");
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to add compliance record");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    if (!newFullName || !newEmail || !newPassword) return;
    setBusy(true);
    try {
      const created = await createUser(token, {
        full_name: newFullName,
        email: newEmail,
        password: newPassword,
        role: newRole,
      });
      setNewFullName("");
      setNewEmail("");
      setNewPassword("");
      notify("ok", `Added ${created.full_name} (${created.role}).`);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to create user");
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleUser(userId: string) {
    try {
      await toggleUserStatus(token, userId);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to update user status");
    }
  }

  async function handleCreateEmployee(e: React.FormEvent) {
    e.preventDefault();
    if (!empCode || !empName) return;
    setBusy(true);
    try {
      await createEmployee(token, trust.id, {
        employee_code: empCode,
        full_name: empName,
        designation: empDesig,
        department: "Operations",
        pan: empPan || undefined,
        monthly_gross: Number(empGross),
      });
      setEmpCode("");
      setEmpName("");
      setEmpPan("");
      notify("ok", "Employee added and statutory salary computed.");
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to add employee");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateBuilding(e: React.FormEvent) {
    e.preventDefault();
    if (!bldgCode || !bldgName) return;
    setBusy(true);
    try {
      const b = await createBuilding(token, trust.id, { code: bldgCode, name: bldgName, gender_type: "Universal" });
      setBldgCode("");
      setBldgName("");
      setRoomBldgId(b.id);
      notify("ok", `Building ${b.name} added.`);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to add building");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateRoom(e: React.FormEvent) {
    e.preventDefault();
    if (!roomBldgId || !roomNumber) return;
    setBusy(true);
    try {
      await createRoom(token, trust.id, {
        building_id: roomBldgId,
        room_number: roomNumber,
        floor: 1,
        room_type: "Double",
        bed_capacity: Number(roomCap),
        occupied_beds: 0,
      });
      setRoomNumber("");
      notify("ok", "Room added.");
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to add room");
    } finally {
      setBusy(false);
    }
  }

  async function handleAllocateRoom(e: React.FormEvent) {
    e.preventDefault();
    if (!roomBldgId || !allocGuest) return;
    setBusy(true);
    try {
      const res = await allocateRoom(token, trust.id, {
        building_id: roomBldgId,
        occupant_id: `occ-${Date.now()}`,
        occupant_name: allocGuest,
      });
      setAllocGuest("");
      notify(res.result.success ? "ok" : "err", res.result.message);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Allocation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handlePostJournalEntry(e: React.FormEvent) {
    e.preventDefault();
    if (!jeNarration) return;
    setBusy(true);
    try {
      const created = await createJournalEntry(token, trust.id, {
        entry_date: jeDate,
        narration: jeNarration,
        reference_no: jeRef || undefined,
        lines: jeLines,
      });
      setJeNarration("");
      setJeRef("");
      setJeLines([
        { account_name: "Bank - SBI", account_type: "ASSET", debit: 0, credit: 0 },
        { account_name: "Donation Income (80G)", account_type: "INCOME", debit: 0, credit: 0 },
      ]);
      notify("ok", `Posted ${created.entry_number} (₹${created.total_debit.toFixed(2)}).`);
      await refreshAll();
    } catch (err) {
      notify("err", err instanceof Error ? err.message : "Failed to post journal entry");
    } finally {
      setBusy(false);
    }
  }

  const navItems: { id: NavSection; label: string; icon: React.ReactNode; adminOnly?: boolean }[] = [
    { id: "dashboard", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: "documents", label: "Documents", icon: <FileText className="h-4 w-4" /> },
    { id: "bills", label: "Bills & Expenses", icon: <Receipt className="h-4 w-4" /> },
    { id: "journal", label: "Journal Entries", icon: <BookOpen className="h-4 w-4" /> },
    { id: "inventory", label: "Inventory", icon: <Package className="h-4 w-4" /> },
    { id: "employees", label: "Employees", icon: <Briefcase className="h-4 w-4" /> },
    { id: "rooms", label: "Buildings & Rooms", icon: <BedDouble className="h-4 w-4" /> },
    { id: "compliance", label: "Compliance", icon: <ClipboardCheck className="h-4 w-4" /> },
    { id: "users", label: "Users & Access", icon: <Users className="h-4 w-4" />, adminOnly: true },
    { id: "audit", label: "Activity Log", icon: <Activity className="h-4 w-4" /> },
  ];

  const sectionTitles: Record<NavSection, string> = {
    dashboard: "Executive Dashboard",
    documents: "Trust Document Vault",
    bills: "Bills & Vendor Expenses",
    journal: "General Journal Entries",
    inventory: "Inventory & Supplies",
    employees: "Employees & Payroll",
    rooms: "Buildings & Room Management",
    compliance: "Statutory Compliance (12A / 80G / FCRA)",
    users: "Users & Role Management",
    audit: "Admin & Staff Activity Log",
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/50 backdrop-blur-xs lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Fixed Sidebar (Slide-over drawer on mobile, fixed 100dvh on lg+) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex h-dvh w-64 flex-col border-r border-slate-800/40 text-slate-100 transition-transform duration-200 lg:translate-x-0 ${
          mobileMenuOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        style={{
          background: "linear-gradient(180deg, #0f172a 0%, #312e81 55%, #be123c 100%)",
        }}
      >
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Building2 className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="text-base font-bold tracking-tight text-white">TrustWise</div>
              <div className="truncate text-[11px] text-slate-400">{trust.code}</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {navItems
            .filter((item) => !item.adminOnly || isAdmin)
            .map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setSection(item.id);
                  setMobileMenuOpen(false);
                }}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  section === item.id
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="mb-3 flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-500/20 text-xs font-bold text-indigo-300">
              {user.full_name.slice(0, 2).toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-white">{user.full_name}</div>
              <div className="truncate text-[11px] text-slate-400">{user.role.replace("_", " ")}</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-h-screen min-w-0 flex-1 flex-col lg:pl-64">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6 sm:py-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-bold text-slate-900 sm:text-lg">{sectionTitles[section]}</h1>
              <p className="truncate text-xs text-slate-500">{trust.name}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void refreshAll()}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 sm:px-3"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Refresh</span>
          </button>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          {toast && (
            <div
              className={`mb-5 rounded-lg border px-4 py-3 text-sm font-medium ${
                toast.type === "ok"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-rose-200 bg-rose-50 text-rose-800"
              }`}
            >
              {toast.text}
            </div>
          )}

          {/* DASHBOARD */}
          {section === "dashboard" && (
            <div className="space-y-6">
              {/* Executive Welcome Banner */}
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6">
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-indigo-600">
                    <span>{trust.code}</span>
                    {trust.section_12a_number && <span>&middot; 12A: {trust.section_12a_number}</span>}
                    {trust.section_80g_number && <span>&middot; 80G: {trust.section_80g_number}</span>}
                  </div>
                  <h2 className="mt-1 text-xl font-bold tracking-tight text-slate-900">
                    Welcome back, {user.full_name}
                  </h2>
                  <p className="mt-1 text-xs text-slate-500">
                    Signed in as {user.role.replace("_", " ")} &middot; All Trust actions are tracked in the Audit Log
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setSection("bills")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
                  >
                    <Receipt className="h-3.5 w-3.5" /> Record Bill
                  </button>
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => setSection("users")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-bold text-slate-950 shadow-xs transition hover:bg-amber-400"
                    >
                      <UserPlus className="h-3.5 w-3.5" /> Add User
                    </button>
                  )}
                </div>
              </div>

              {/* 4 KPI Cards */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <KpiCard
                  label="Trust Documents"
                  value={String(summary?.documents_count ?? 0)}
                  sub={`${summary?.online_peers_count ?? 0} office PCs online`}
                  icon={<FileText className="h-5 w-5 text-indigo-600" />}
                  accent="bg-indigo-50"
                />
                <KpiCard
                  label="Pending Bills"
                  value={String(summary?.pending_bills_count ?? 0)}
                  sub={`₹${(summary?.pending_bills_amount ?? 0).toLocaleString("en-IN")} payable`}
                  icon={<Receipt className="h-5 w-5 text-rose-600" />}
                  accent="bg-rose-50"
                />
                <KpiCard
                  label="Inventory Items"
                  value={String(summary?.inventory_count ?? 0)}
                  sub={`${summary?.low_stock_count ?? 0} low stock alert(s)`}
                  icon={<Package className="h-5 w-5 text-amber-600" />}
                  accent="bg-amber-50"
                />
                <KpiCard
                  label="Team Members"
                  value={String(summary?.users_count ?? 0)}
                  sub="Active Trust accounts"
                  icon={<Users className="h-5 w-5 text-emerald-600" />}
                  accent="bg-emerald-50"
                />
              </div>

              {/* Visual Analytics Row */}
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                {/* Bills Breakdown */}
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="mb-4 flex items-center justify-between">
                    <h2 className="text-sm font-bold text-slate-900">Bills &amp; Disbursement Status</h2>
                    <button
                      type="button"
                      onClick={() => setSection("bills")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Manage bills &rarr;
                    </button>
                  </div>
                  <div className="space-y-3.5">
                    {(["PENDING", "APPROVED", "PAID"] as const).map((st) => {
                      const matching = bills.filter((b) => b.status === st);
                      const amt = matching.reduce((acc, b) => acc + b.net_payable_amount, 0);
                      const pct = bills.length > 0 ? Math.round((matching.length / bills.length) * 100) : 0;
                      const barColor =
                        st === "PAID" ? "bg-emerald-500" : st === "APPROVED" ? "bg-indigo-500" : "bg-amber-500";
                      return (
                        <div key={st}>
                          <div className="mb-1 flex items-center justify-between text-xs">
                            <span className="font-semibold text-slate-700">
                              {st} ({matching.length})
                            </span>
                            <span className="font-mono font-semibold text-slate-900">
                              ₹{amt.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                            <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Compliance & Stock Health */}
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="mb-4 flex items-center justify-between">
                    <h2 className="text-sm font-bold text-slate-900">Compliance &amp; Stock Health</h2>
                    <button
                      type="button"
                      onClick={() => setSection("compliance")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      View filings &rarr;
                    </button>
                  </div>
                  {(() => {
                    const filedCount = compliance.filter((c) => c.status === "FILED").length;
                    const compPct = compliance.length > 0 ? Math.round((filedCount / compliance.length) * 100) : 0;
                    const healthyInv = inventory.filter((i) => i.current_stock > i.min_reorder_level).length;
                    const invPct = inventory.length > 0 ? Math.round((healthyInv / inventory.length) * 100) : 100;
                    return (
                      <div className="space-y-4">
                        <div>
                          <div className="mb-1 flex justify-between text-xs">
                            <span className="font-semibold text-slate-700">
                              Statutory Filings Completed ({filedCount}/{compliance.length})
                            </span>
                            <span className="font-semibold text-indigo-600">{compPct}%</span>
                          </div>
                          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                            <div className="h-full rounded-full bg-indigo-600" style={{ width: `${compPct}%` }} />
                          </div>
                        </div>
                        <div>
                          <div className="mb-1 flex justify-between text-xs">
                            <span className="font-semibold text-slate-700">
                              Healthy Inventory SKUs ({healthyInv}/{inventory.length})
                            </span>
                            <span className="font-semibold text-emerald-600">{invPct}%</span>
                          </div>
                          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                            <div className="h-full rounded-full bg-emerald-500" style={{ width: `${invPct}%` }} />
                          </div>
                        </div>
                      </div>
                    );
                  })()}
                </div>
              </div>

              {/* Recent Activity + Office Workstations */}
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
                  <div className="mb-4 flex items-center justify-between">
                    <h2 className="text-sm font-bold text-slate-900">Recent Admin &amp; Team Activity</h2>
                    <button
                      type="button"
                      onClick={() => setSection("audit")}
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      View full log &rarr;
                    </button>
                  </div>
                  <div className="divide-y divide-slate-100">
                    {(summary?.recent_logs ?? []).map((log) => (
                      <div key={log.id} className="flex items-start justify-between gap-4 py-2.5 text-sm">
                        <div className="flex items-start gap-3">
                          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-[10px] font-bold text-indigo-700">
                            {log.actor_name.slice(0, 2).toUpperCase()}
                          </div>
                          <div>
                            <span className="font-semibold text-slate-900">{log.actor_name}</span>{" "}
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                              {log.actor_role}
                            </span>
                            <div className="mt-0.5 text-xs text-slate-600">{log.details}</div>
                          </div>
                        </div>
                        <span className="shrink-0 text-[11px] text-slate-400">
                          {new Date(log.created_at).toLocaleString()}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                  <h2 className="mb-4 text-sm font-bold text-slate-900">Office Workstations</h2>
                  <div className="space-y-3">
                    {peers.length === 0 && (
                      <p className="text-xs text-slate-500">
                        No workstations registered yet. Upload a document to connect this PC.
                      </p>
                    )}
                    {peers.map((p) => (
                      <div
                        key={p.id}
                        className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5"
                      >
                        <div>
                          <div className="text-xs font-semibold text-slate-900">{p.node_name}</div>
                          <div className="font-mono text-[11px] text-slate-500">{p.lan_ip}</div>
                        </div>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            p.is_online ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-600"
                          }`}
                        >
                          {p.is_online ? "Online" : "Offline"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* DOCUMENTS */}
          {section === "documents" && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handleUploadDoc(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <h2 className="mb-3 text-sm font-bold text-slate-900">Upload Trust Document</h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                  <input
                    value={docTitle}
                    onChange={(e) => setDocTitle(e.target.value)}
                    placeholder="Document title (e.g., Audit Report FY25-26)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-600"
                  />
                  <select
                    value={docCategory}
                    onChange={(e) => setDocCategory(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-600"
                  >
                    <option value="TRUST_DEED">Trust Deed</option>
                    <option value="AUDIT_REPORT">Audit Report (10B)</option>
                    <option value="FCRA_FILING">FCRA Filing</option>
                    <option value="DONOR_RECEIPT">80G Donor Receipt</option>
                    <option value="MINUTES">Trustee Minutes</option>
                    <option value="VENDOR_BILL">Vendor Bill Scan</option>
                  </select>
                  <input
                    type="file"
                    onChange={(e) => setDocFile(e.target.files?.[0] ?? null)}
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-600"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Upload className="h-4 w-4" /> Upload Document
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Document</th>
                      <th className="px-4 py-3">Category</th>
                      <th className="px-4 py-3">Uploaded By</th>
                      <th className="px-4 py-3">Stored On</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {documents.map((d) => (
                      <tr key={d.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{d.title}</div>
                          <div className="text-xs text-slate-500">
                            {d.original_filename} &middot; {(d.file_size / 1024).toFixed(1)} KB
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                            {d.category}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-slate-700">{d.uploaded_by}</td>
                        <td className="px-4 py-3 text-xs">
                          {d.replicas.map((r) => (
                            <span
                              key={r.peer_node_id}
                              className={`mr-1.5 inline-block rounded-full px-2 py-0.5 font-medium ${
                                r.is_online ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                              }`}
                            >
                              {r.node_name}
                            </span>
                          ))}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => void handleDownloadDoc(d.id)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            <Download className="h-3.5 w-3.5" /> Download
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* BILLS */}
          {section === "bills" && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handleAddBill(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <h2 className="mb-3 text-sm font-bold text-slate-900">Record Vendor Bill</h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
                  <input
                    required
                    value={vendorName}
                    onChange={(e) => setVendorName(e.target.value)}
                    placeholder="Vendor Name"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    value={billDesc}
                    onChange={(e) => setBillDesc(e.target.value)}
                    placeholder="Description"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="number"
                    value={billQty}
                    onChange={(e) => setBillQty(e.target.value)}
                    placeholder="Qty"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    type="number"
                    value={billPrice}
                    onChange={(e) => setBillPrice(e.target.value)}
                    placeholder="Unit Price (₹)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="number"
                    value={gstRate}
                    onChange={(e) => setGstRate(e.target.value)}
                    placeholder="GST %"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    <Plus className="h-4 w-4" /> Add Bill
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Bill #</th>
                      <th className="px-4 py-3">Vendor &amp; Description</th>
                      <th className="px-4 py-3">GST / TDS</th>
                      <th className="px-4 py-3">Net Payable</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {bills.map((b) => (
                      <tr key={b.id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-700">{b.bill_number}</td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{b.vendor_name}</div>
                          <div className="text-xs text-slate-500">{b.description}</div>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          GST ₹{b.total_gst_amount.toFixed(2)} &middot; TDS ₹{b.tds_amount.toFixed(2)}
                        </td>
                        <td className="px-4 py-3 font-semibold text-slate-900">
                          ₹{b.net_payable_amount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                        </td>
                        <td className="px-4 py-3">
                          <select
                            value={b.status}
                            onChange={(e) =>
                              void handleBillStatusChange(b.id, e.target.value as "PENDING" | "APPROVED" | "PAID")
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700"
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
              </div>
            </div>
          )}

          {/* JOURNAL ENTRIES */}
          {section === "journal" && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handlePostJournalEntry(e)}
                className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold text-slate-900">New General Journal Entry (Double-Entry)</h2>
                  {(() => {
                    const td = jeLines.reduce((s, l) => s + (Number(l.debit) || 0), 0);
                    const tc = jeLines.reduce((s, l) => s + (Number(l.credit) || 0), 0);
                    const balanced = td > 0 && Math.abs(td - tc) < 0.01;
                    return (
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          balanced ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        Dr ₹{td.toFixed(2)} &middot; Cr ₹{tc.toFixed(2)} ({balanced ? "Balanced" : "Unbalanced"})
                      </span>
                    );
                  })()}
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <input
                    required
                    type="date"
                    value={jeDate}
                    onChange={(e) => setJeDate(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    value={jeNarration}
                    onChange={(e) => setJeNarration(e.target.value)}
                    placeholder="Narration (e.g., Received 80G donation)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    value={jeRef}
                    onChange={(e) => setJeRef(e.target.value)}
                    placeholder="Reference # (optional)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div className="space-y-2">
                  {jeLines.map((line, idx) => (
                    <div key={idx} className="grid grid-cols-1 gap-2 md:grid-cols-4">
                      <input
                        required
                        value={line.account_name}
                        onChange={(e) =>
                          setJeLines((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, account_name: e.target.value } : item))
                          )
                        }
                        placeholder="Account Name"
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                      <select
                        value={line.account_type}
                        onChange={(e) =>
                          setJeLines((prev) =>
                            prev.map((item, i) =>
                              i === idx
                                ? { ...item, account_type: e.target.value as JournalLine["account_type"] }
                                : item
                            )
                          )
                        }
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      >
                        <option value="ASSET">ASSET</option>
                        <option value="LIABILITY">LIABILITY</option>
                        <option value="INCOME">INCOME</option>
                        <option value="EXPENSE">EXPENSE</option>
                        <option value="CORPUS">CORPUS</option>
                      </select>
                      <input
                        type="number"
                        min={0}
                        step="0.01"
                        value={line.debit}
                        onChange={(e) =>
                          setJeLines((prev) =>
                            prev.map((item, i) =>
                              i === idx ? { ...item, debit: Number(e.target.value), credit: 0 } : item
                            )
                          )
                        }
                        placeholder="Debit (₹)"
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                      <input
                        type="number"
                        min={0}
                        step="0.01"
                        value={line.credit}
                        onChange={(e) =>
                          setJeLines((prev) =>
                            prev.map((item, i) =>
                              i === idx ? { ...item, credit: Number(e.target.value), debit: 0 } : item
                            )
                          )
                        }
                        placeholder="Credit (₹)"
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap justify-between gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setJeLines((prev) => [
                        ...prev,
                        { account_name: "", account_type: "EXPENSE", debit: 0, credit: 0 },
                      ])
                    }
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    + Add Line
                  </button>
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Post Journal Entry
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Voucher #</th>
                      <th className="px-4 py-3">Date &amp; Narration</th>
                      <th className="px-4 py-3">Ledger Lines</th>
                      <th className="px-4 py-3">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {journalEntries.map((je) => (
                      <tr key={je.id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-indigo-700">
                          {je.entry_number}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{je.narration}</div>
                          <div className="text-xs text-slate-500">
                            {je.entry_date} {je.reference_no ? `· Ref: ${je.reference_no}` : ""} &middot; By{" "}
                            {je.created_by}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-700">
                          {je.lines.map((l, idx) => (
                            <div key={l.id || idx}>
                              {l.account_name} ({l.account_type}):{" "}
                              {l.debit > 0 ? `Dr ₹${l.debit.toFixed(2)}` : `Cr ₹${l.credit.toFixed(2)}`}
                            </div>
                          ))}
                        </td>
                        <td className="px-4 py-3 font-semibold text-slate-900">
                          ₹{je.total_debit.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* INVENTORY */}
          {section === "inventory" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-sm font-bold text-slate-900">Add / Update Inventory Item</h2>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleCheckReorder()}
                    className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                  >
                    Check Low-Stock Alerts
                  </button>
                </div>
                <form onSubmit={(e) => void handleAddInventory(e)} className="grid grid-cols-1 gap-3 md:grid-cols-6">
                  <input
                    required
                    value={sku}
                    onChange={(e) => setSku(e.target.value)}
                    placeholder="SKU (e.g., MED-01)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    value={itemName}
                    onChange={(e) => setItemName(e.target.value)}
                    placeholder="Item Name"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="number"
                    value={stockQty}
                    onChange={(e) => setStockQty(e.target.value)}
                    placeholder="Stock Qty"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="number"
                    value={reorderLevel}
                    onChange={(e) => setReorderLevel(e.target.value)}
                    placeholder="Min Level"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="number"
                    value={unitCost}
                    onChange={(e) => setUnitCost(e.target.value)}
                    placeholder="Unit Cost (₹)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    Save Item
                  </button>
                </form>

                {reorderAlerts.length > 0 && (
                  <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                    <strong>Low-Stock Reorder Alerts:</strong>{" "}
                    {reorderAlerts.map((a) => `${a.name} (${a.current_stock}/${a.min_reorder_level})`).join(" · ")}
                  </div>
                )}
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">SKU</th>
                      <th className="px-4 py-3">Item Name</th>
                      <th className="px-4 py-3">In Stock</th>
                      <th className="px-4 py-3">Min Reorder Level</th>
                      <th className="px-4 py-3">Unit Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {inventory.map((it) => (
                      <tr key={it.id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-700">{it.sku}</td>
                        <td className="px-4 py-3 font-medium text-slate-900">{it.name}</td>
                        <td className="px-4 py-3 font-semibold">{it.current_stock}</td>
                        <td className="px-4 py-3 text-slate-600">{it.min_reorder_level}</td>
                        <td className="px-4 py-3 text-slate-700">₹{it.unit_cost.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* EMPLOYEES */}
          {section === "employees" && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handleCreateEmployee(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <h2 className="mb-3 text-sm font-bold text-slate-900">Add Employee</h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
                  <input
                    required
                    value={empCode}
                    onChange={(e) => setEmpCode(e.target.value)}
                    placeholder="Code (EMP-01)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    value={empName}
                    onChange={(e) => setEmpName(e.target.value)}
                    placeholder="Full Name"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    value={empDesig}
                    onChange={(e) => setEmpDesig(e.target.value)}
                    placeholder="Designation"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    value={empPan}
                    onChange={(e) => setEmpPan(e.target.value)}
                    placeholder="PAN (optional)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    type="number"
                    value={empGross}
                    onChange={(e) => setEmpGross(e.target.value)}
                    placeholder="Monthly Gross (₹)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    + Add Employee
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Code</th>
                      <th className="px-4 py-3">Name &amp; Role</th>
                      <th className="px-4 py-3">Gross Salary</th>
                      <th className="px-4 py-3">Net In-Hand</th>
                      <th className="px-4 py-3">KYC Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {employees.map((emp) => (
                      <tr key={emp.id}>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-700">
                          {emp.employee_code}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{emp.full_name}</div>
                          <div className="text-xs text-slate-500">{emp.designation}</div>
                        </td>
                        <td className="px-4 py-3">₹{emp.monthly_gross.toLocaleString("en-IN")}</td>
                        <td className="px-4 py-3 font-semibold text-slate-900">
                          ₹{emp.net_in_hand_salary.toLocaleString("en-IN")}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              emp.kyc_verified ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {emp.kyc_verified ? "KYC Verified" : "Pending KYC"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* BUILDINGS & ROOMS */}
          {section === "rooms" && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <KpiCard
                  label="Buildings"
                  value={String(roomSummary?.total_buildings ?? 0)}
                  sub="Active wings"
                  icon={<Building2 className="h-5 w-5 text-indigo-600" />}
                  accent="bg-indigo-50"
                />
                <KpiCard
                  label="Occupied Rooms"
                  value={String((roomSummary?.occupied_rooms ?? 0) + (roomSummary?.partially_occupied_rooms ?? 0))}
                  sub={`of ${roomSummary?.total_rooms ?? 0} total rooms`}
                  icon={<BedDouble className="h-5 w-5 text-rose-600" />}
                  accent="bg-rose-50"
                />
                <KpiCard
                  label="Unoccupied Rooms"
                  value={String(roomSummary?.unoccupied_rooms ?? 0)}
                  sub={`${roomSummary?.vacant_beds ?? 0} vacant beds`}
                  icon={<BedDouble className="h-5 w-5 text-emerald-600" />}
                  accent="bg-emerald-50"
                />
                <KpiCard
                  label="Occupancy Rate"
                  value={`${roomSummary?.occupancy_rate_pct ?? 0}%`}
                  sub={`${roomSummary?.occupied_beds ?? 0}/${roomSummary?.total_beds ?? 0} beds`}
                  icon={<Activity className="h-5 w-5 text-amber-600" />}
                  accent="bg-amber-50"
                />
              </div>

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                <form
                  onSubmit={(e) => void handleCreateBuilding(e)}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3"
                >
                  <h2 className="text-sm font-bold text-slate-900">Add Building / Wing</h2>
                  <input
                    required
                    value={bldgCode}
                    onChange={(e) => setBldgCode(e.target.value)}
                    placeholder="Code (e.g. WING-A)"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    value={bldgName}
                    onChange={(e) => setBldgName(e.target.value)}
                    placeholder="Building Name"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    + Add Building
                  </button>
                </form>

                <form
                  onSubmit={(e) => void handleCreateRoom(e)}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3"
                >
                  <h2 className="text-sm font-bold text-slate-900">Add Room</h2>
                  <select
                    value={roomBldgId}
                    onChange={(e) => setRoomBldgId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    {buildings.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.code} — {b.name}
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      required
                      value={roomNumber}
                      onChange={(e) => setRoomNumber(e.target.value)}
                      placeholder="Room # (101)"
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <input
                      type="number"
                      min={1}
                      value={roomCap}
                      onChange={(e) => setRoomCap(e.target.value)}
                      placeholder="Beds"
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    + Add Room
                  </button>
                </form>

                <form
                  onSubmit={(e) => void handleAllocateRoom(e)}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3"
                >
                  <h2 className="text-sm font-bold text-slate-900">Allocate Bed / Room</h2>
                  <select
                    value={roomBldgId}
                    onChange={(e) => setRoomBldgId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    {buildings.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.code} — {b.name}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    value={allocGuest}
                    onChange={(e) => setAllocGuest(e.target.value)}
                    placeholder="Resident / Guest Name"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700"
                  >
                    Allocate Room
                  </button>
                </form>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Building</th>
                      <th className="px-4 py-3">Total Rooms</th>
                      <th className="px-4 py-3">Occupied</th>
                      <th className="px-4 py-3">Unoccupied</th>
                      <th className="px-4 py-3">Vacant Beds</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(roomSummary?.buildings ?? []).map((b) => (
                      <tr key={b.building_code}>
                        <td className="px-4 py-3 font-semibold text-slate-900">
                          {b.building_name} <span className="font-mono text-xs text-slate-500">({b.building_code})</span>
                        </td>
                        <td className="px-4 py-3">{b.total_rooms}</td>
                        <td className="px-4 py-3 text-rose-600 font-semibold">
                          {b.occupied_rooms + b.partially_occupied_rooms}
                        </td>
                        <td className="px-4 py-3 text-emerald-600 font-semibold">{b.unoccupied_rooms}</td>
                        <td className="px-4 py-3">{b.vacant_beds}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* COMPLIANCE */}
          {section === "compliance" && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handleAddCompliance(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <h2 className="mb-3 text-sm font-bold text-slate-900">Add Statutory Filing Record</h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
                  <input
                    value={fiscalYear}
                    onChange={(e) => setFiscalYear(e.target.value)}
                    placeholder="FY (e.g. 2025-26)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <select
                    value={filingType}
                    onChange={(e) => setFilingType(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="AUDIT_10B">Form 10B Audit</option>
                    <option value="12A">Section 12A Renewal</option>
                    <option value="80G">Section 80G Renewal</option>
                    <option value="FCRA">FCRA Annual Return</option>
                    <option value="ITR7">ITR-7 Filing</option>
                  </select>
                  <select
                    value={filingStatus}
                    onChange={(e) => setFilingStatus(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="PENDING">PENDING</option>
                    <option value="IN_REVIEW">IN REVIEW</option>
                    <option value="FILED">FILED</option>
                  </select>
                  <input
                    value={filingNotes}
                    onChange={(e) => setFilingNotes(e.target.value)}
                    placeholder="Notes"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    Add Record
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Fiscal Year</th>
                      <th className="px-4 py-3">Filing Type</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {compliance.map((c) => (
                      <tr key={c.id}>
                        <td className="px-4 py-3 font-semibold">{c.fiscal_year}</td>
                        <td className="px-4 py-3">{c.filing_type}</td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              c.status === "FILED"
                                ? "bg-emerald-100 text-emerald-700"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {c.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-slate-600">{c.notes || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* USERS & ACCESS (ADMIN ONLY) */}
          {section === "users" && isAdmin && (
            <div className="space-y-6">
              <form
                onSubmit={(e) => void handleCreateUser(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
                  <UserPlus className="h-4 w-4 text-indigo-600" /> Add Trust Team Member
                </h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
                  <input
                    required
                    value={newFullName}
                    onChange={(e) => setNewFullName(e.target.value)}
                    placeholder="Full Name"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    type="email"
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    placeholder="Email Address"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    required
                    type="password"
                    minLength={6}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Temporary Password"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <select
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value as UserRole)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="TRUST_ADMIN">Trust Admin</option>
                    <option value="TRUSTEE">Trustee</option>
                    <option value="ACCOUNTANT">Accountant</option>
                    <option value="AUDITOR">Auditor</option>
                    <option value="STAFF">Staff</option>
                  </select>
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    + Add User
                  </button>
                </div>
              </form>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Name</th>
                      <th className="px-4 py-3">Email</th>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td className="px-4 py-3 font-semibold text-slate-900">{u.full_name}</td>
                        <td className="px-4 py-3 text-slate-600">{u.email}</td>
                        <td className="px-4 py-3">
                          <span className="inline-flex items-center gap-1 rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-700">
                            <Shield className="h-3 w-3" /> {u.role}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              u.is_active ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-600"
                            }`}
                          >
                            {u.is_active ? "Active" : "Inactive"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          {u.id !== user.id && (
                            <button
                              type="button"
                              onClick={() => void handleToggleUser(u.id)}
                              className="rounded-lg border border-slate-200 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                            >
                              {u.is_active ? "Deactivate" : "Activate"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ACTIVITY / AUDIT LOG */}
          {section === "audit" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                <div className="text-sm font-semibold text-slate-800">
                  Showing who performed each task across the Trust
                </div>
                <select
                  value={auditActorFilter}
                  onChange={(e) => setAuditActorFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
                >
                  <option value="">All Admins &amp; Team Members</option>
                  {users.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.role})
                    </option>
                  ))}
                </select>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Time</th>
                      <th className="px-4 py-3">Performed By</th>
                      <th className="px-4 py-3">Task / Action</th>
                      <th className="px-4 py-3">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditLogs.map((l) => (
                      <tr key={l.id}>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {new Date(l.created_at).toLocaleString()}
                        </td>
                        <td className="px-4 py-3">
                          <span className="font-semibold text-slate-900">{l.actor_name}</span>{" "}
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                            {l.actor_role}
                          </span>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-indigo-700">{l.action}</td>
                        <td className="px-4 py-3 text-slate-700">{l.details}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  icon,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
  accent: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:shadow-md">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</div>
        <div className={`flex h-9 w-9 items-center justify-center rounded-lg ${accent}`}>{icon}</div>
      </div>
      <div className="mt-3 text-2xl font-bold text-slate-900">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{sub}</div>
    </div>
  );
}

