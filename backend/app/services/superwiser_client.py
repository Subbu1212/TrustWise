from datetime import date
from typing import Any
import uuid

import httpx

from app.core.config import settings


def _headers() -> dict[str, str]:
    return {"X-SuperWiser-Key": settings.SUPERWISER_API_KEY}


async def solve_inventory_reorder_via_superwiser(items: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Inventory & Asset Microservice (/api/v1/inventory/solve-reorder)."""
    payload = {
        "as_of_date": date.today().isoformat(),
        "items": items,
    }
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/inventory/solve-reorder",
                json=payload,
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass

    # Local fallback when SuperWiser service (port 8001) is offline
    reorder_alerts = [
        {
            "sku": it["sku"],
            "name": it["name"],
            "current_stock": it["current_stock"],
            "min_reorder_level": it["min_reorder_level"],
            "deficit_to_reorder": max(0.0, it["min_reorder_level"] - it["current_stock"]),
            "urgency": "CRITICAL" if it["current_stock"] <= 0 else "HIGH",
        }
        for it in items
        if it["current_stock"] <= it["min_reorder_level"]
    ]
    return False, {
        "total_items_evaluated": len(items),
        "reorder_alerts": reorder_alerts,
        "expired_items": [],
        "near_expiry_items": [],
        "note": "Computed locally (SuperWiser API offline)",
    }


async def compute_bill_via_superwiser(
    bill_number: str | None,
    vendor_name: str,
    vendor_gstin: str,
    vendor_pan: str,
    description: str,
    quantity: float,
    unit_price: float,
    gst_rate_percent: float,
    tds_rate_percent: float,
    is_inter_state: bool,
) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Financial Audit Microservice (/api/v1/financial-audit/generate-invoice)."""
    generated_num = bill_number or f"BILL-{uuid.uuid4().hex[:8].upper()}"
    payload = {
        "invoice_number": generated_num,
        "invoice_type": "VENDOR_DISBURSEMENT",
        "counterparty_name": vendor_name,
        "counterparty_pan": vendor_pan,
        "counterparty_gstin": vendor_gstin,
        "is_inter_state": is_inter_state,
        "tds_rate_percent": tds_rate_percent,
        "line_items": [
            {
                "description": description,
                "quantity": quantity,
                "unit_price": unit_price,
                "gst_rate_percent": gst_rate_percent,
                "is_educational_exempt": False,
            }
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/financial-audit/generate-invoice",
                json=payload,
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass

    # Local fallback when SuperWiser service (port 8001) is offline
    subtotal = round(quantity * unit_price, 2)
    total_gst = round(subtotal * (gst_rate_percent / 100.0), 2)
    tds = round(subtotal * (tds_rate_percent / 100.0), 2)
    net_payable = round(subtotal + total_gst - tds, 2)
    return False, {
        "invoice_number": generated_num,
        "subtotal_amount": subtotal,
        "total_gst_amount": total_gst,
        "tds_amount": tds,
        "net_payable_amount": net_payable,
        "verification_seal": None,
    }


async def audit_employee_kyc_via_superwiser(
    pan: str | None, uan: str | None, ifsc: str | None, account_no: str | None
) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Employee Microservice (/api/v1/employee/kyc-audit)."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/employee/kyc-audit",
                json={"pan": pan, "uan": uan, "ifsc": ifsc, "account_no": account_no},
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass
    return False, {"is_fully_compliant": bool(pan and uan and ifsc and account_no)}


async def compute_salary_via_superwiser(monthly_gross: float) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Employee Microservice (/api/v1/employee/salary-structure)."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/employee/salary-structure",
                json={"monthly_gross": monthly_gross, "is_metro_city": False, "opt_out_pf": False},
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass
    return False, {"gross_salary": monthly_gross, "net_in_hand_salary": round(monthly_gross * 0.88, 2)}


async def run_payroll_via_superwiser(payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Employee Microservice (/api/v1/employee/payroll-run)."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/employee/payroll-run",
                json=payload,
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass
    return False, {"net_salary": payload["monthly_gross"], "note": "Local fallback (SuperWiser offline)"}


async def summarize_rooms_via_superwiser(rooms: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Room Management Microservice (/api/v1/rooms/occupancy-summary)."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/rooms/occupancy-summary",
                json={"rooms": rooms},
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass

    buildings: dict[str, dict[str, Any]] = {}
    occupied = sum(1 for r in rooms if r["occupied_beds"] >= r["bed_capacity"])
    unoccupied = sum(1 for r in rooms if r["occupied_beds"] == 0)
    partial = len(rooms) - occupied - unoccupied
    total_beds = sum(r["bed_capacity"] for r in rooms)
    occ_beds = sum(r["occupied_beds"] for r in rooms)
    for r in rooms:
        b = buildings.setdefault(
            r["building_code"],
            {
                "building_code": r["building_code"],
                "building_name": r.get("building_name", r["building_code"]),
                "total_rooms": 0,
                "occupied_rooms": 0,
                "partially_occupied_rooms": 0,
                "unoccupied_rooms": 0,
                "total_beds": 0,
                "occupied_beds": 0,
                "vacant_beds": 0,
            },
        )
        b["total_rooms"] += 1
        b["total_beds"] += r["bed_capacity"]
        b["occupied_beds"] += r["occupied_beds"]
        b["vacant_beds"] += max(0, r["bed_capacity"] - r["occupied_beds"])
        if r["occupied_beds"] == 0:
            b["unoccupied_rooms"] += 1
        elif r["occupied_beds"] >= r["bed_capacity"]:
            b["occupied_rooms"] += 1
        else:
            b["partially_occupied_rooms"] += 1

    return False, {
        "total_buildings": len(buildings),
        "total_rooms": len(rooms),
        "occupied_rooms": occupied,
        "partially_occupied_rooms": partial,
        "unoccupied_rooms": unoccupied,
        "total_beds": total_beds,
        "occupied_beds": occ_beds,
        "vacant_beds": max(0, total_beds - occ_beds),
        "occupancy_rate_pct": round((occ_beds / total_beds) * 100, 2) if total_beds else 0.0,
        "buildings": list(buildings.values()),
    }


async def allocate_room_via_superwiser(payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Call SuperWiser Room Management Microservice (/api/v1/rooms/allocate)."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                f"{settings.SUPERWISER_API_URL.rstrip('/')}/api/v1/rooms/allocate",
                json=payload,
                headers=_headers(),
            )
            if resp.status_code == 200:
                return True, resp.json()
    except httpx.HTTPError:
        pass

    for r in payload["rooms"]:
        if r["occupied_beds"] < r["bed_capacity"]:
            return False, {
                "success": True,
                "decision": "APPROVED_AND_ALLOCATED",
                "allocation": {"room_number": r["room_number"], "bed_number": f"Bed-{r['occupied_beds'] + 1}"},
                "db_sync_payload": {
                    "room_update_directive": {
                        "room_number": r["room_number"],
                        "new_occupied_count": r["occupied_beds"] + 1,
                    }
                },
            }
    return False, {"success": False, "decision": "WAITLISTED_NO_VACANCY", "message": "No vacant rooms"}

