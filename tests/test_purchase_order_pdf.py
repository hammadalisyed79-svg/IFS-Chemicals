"""Purchase order PDF must keep supplier, lines, and totals on the page."""
import re
import zlib

from erp_ui import document_print as dp


def _streams(raw: bytes) -> str:
    parts = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", raw, flags=re.S):
        blob = match.group(1).strip(b"\r\n")
        try:
            parts.append(zlib.decompress(blob).decode("latin-1"))
        except zlib.error:
            continue
    return "\n".join(parts)


def _text_x(stream: str) -> list[float]:
    return [float(x) for x, _y in re.findall(r"([\d.]+) ([\d.]+) Td", stream)]


def test_purchase_order_pdf_stays_on_the_page(monkeypatch):
    order = {
        "document_no": "PO-0001",
        "order_date": "2026-12-07",
        "created_at": "2026-12-07 11:25:47",
        "status": "partial",
        "supplier_name": "BIN QASIM PACKAGES (PVT) LTD",
        "supplier_code": "200351",
        "delivery_date": "2026-12-15",
        "subtotal": 565000,
        "discount": 0,
        "tax": 101700,
        "total": 666700,
        "notes": "Deliver at gate 2",
        "created_by": 1,
        "items": [
            {
                "product_code": "RM136",
                "product_name": "EMPTY BOTTLE TOILET CLEANER 500ML",
                "quantity": 20000,
                "ordered_qty": 20000,
                "received_qty": 5000,
                "pending_qty": 15000,
                "unit": "Pcs",
                "rate": 28.25,
                "amount": 565000,
                "standard_weight": 0.04,
                "discount_pct": 0,
                "line_discount": 0,
            }
        ],
    }
    monkeypatch.setattr(dp.db, "get_purchase_order", lambda _i: order)
    monkeypatch.setattr(dp, "get_company_info", lambda: {
        "name": "IFS Chemicals", "address": "Karachi", "ntn": "123", "strn": "456",
    })
    monkeypatch.setattr(dp, "resolve_preparer_name", lambda _uid=None: "Hammad")

    stream = _streams(dp.purchase_order_pdf_bytes(1))
    xs = _text_x(stream)
    assert xs
    assert max(xs) < 560
    assert "BIN QASIM PACKAGES" in stream
    assert "RM136" in stream
    assert "EMPTY BOTTLE" in stream
    assert "500ML" in stream
    assert "666,700.00" in stream
    assert "101,700.00" in stream
    assert "15,000.00" in stream
    assert "Deliver at gate 2" in stream


def test_scraped_pdf_returns_to_the_left_margin(monkeypatch):
    monkeypatch.setattr(dp, "resolve_preparer_name", lambda _uid=None: "")
    html = (
        "<html><head><title>PO-0001</title></head><body>"
        "<p>Supplier BIN QASIM PACKAGES</p>"
        "<table><tr><td>RM136</td><td>EMPTY BOTTLE</td><td>20000</td></tr></table>"
        "<p>Total: Rs. 666,700.00</p></body></html>"
    )
    stream = _streams(dp._scraped_html_pdf_bytes(html, "Purchase Order", include_company=False))
    xs = _text_x(stream)
    assert xs
    assert max(xs) < 80
    assert "666,700.00" in stream
    assert "BIN QASIM PACKAGES" in stream
