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

