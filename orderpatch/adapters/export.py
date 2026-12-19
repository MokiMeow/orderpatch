"""Serialize executed draft lines. Tally, ONDC and GST e-invoice mappings are
built from published formats and have not been tested against live systems.
"""
import csv
from datetime import datetime
from decimal import Decimal
from io import StringIO
import json
import re
from xml.etree import ElementTree as ET

from orderpatch.uqc import GST_UQC
from orderpatch.validate import validate_input


def _tally(lines, party, date, number, unit_names):
    """Sales Order import skeleton. No live Tally test, pricing or ledger allocations."""
    if date is not None:
        if not isinstance(date, str) or not re.fullmatch(r"[0-9]{8}", date):
            raise ValueError("use YYYYMMDD for date")
        datetime.strptime(date, "%Y%m%d")
    if not isinstance(unit_names, dict):
        raise ValueError("unit_names must map codes to Tally symbols")

    def field(parent, tag, value):
        if not isinstance(value, str) or not value.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
            raise ValueError(f"invalid {tag}")
        ET.SubElement(parent, tag).text = value

    root = ET.Element("ENVELOPE")
    field(ET.SubElement(root, "HEADER"), "TALLYREQUEST", "Import Data")
    request = ET.SubElement(ET.SubElement(root, "BODY"), "IMPORTDATA")
    field(ET.SubElement(request, "REQUESTDESC"), "REPORTNAME", "Vouchers")
    message = ET.SubElement(ET.SubElement(request, "REQUESTDATA"), "TALLYMESSAGE")
    voucher = ET.SubElement(message, "VOUCHER", VCHTYPE="Sales Order", ACTION="Create")
    field(voucher, "VOUCHERTYPENAME", "Sales Order")
    for tag, value in (("DATE", date), ("VOUCHERNUMBER", number), ("PARTYLEDGERNAME", party)):
        if value is not None:
            field(voucher, tag, value)
    seen = set()
    for line in lines:
        if line["name"].casefold() in seen:
            raise ValueError("Tally needs distinct stock item names")
        seen.add(line["name"].casefold())
        item = ET.SubElement(voucher, "ALLINVENTORYENTRIES.LIST")
        field(item, "STOCKITEMNAME", line["name"])
        field(item, "ISDEEMEDPOSITIVE", "No")
        symbol = unit_names.get(line["unit"], line["unit"])
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("invalid Tally unit symbol")
        qty = f"{Decimal(str(line['qty'])):f} {symbol}"
        field(item, "ACTUALQTY", qty)
        field(item, "BILLEDQTY", qty)
    return ET.tostring(root, encoding="unicode")


def _ondc(lines):
    """ONDC order.items subset, no live ONDC test. No implicit weight to count conversion."""
    items = []
    for line in lines:
        if line["unit"] not in {"PCS", "NOS", "UNT"} or line["qty"] % 1:
            raise ValueError("ONDC requires a whole sellable item count")
        items.append({"id": line["sku"], "quantity": {"count": int(line["qty"])}})
    return {"order": {"items": items}}


def _einvoice(lines):
    """GST ItemList subset, no live IRP test. HSN, value and tax must come from the ERP."""
    items = []
    for i, line in enumerate(lines, 1):
        if line["unit"] not in GST_UQC:
            raise ValueError("verify and map the base unit to a GST UQC before exporting")
        items.append(dict(SlNo=str(i), PrdDesc=line["name"], Qty=line["qty"], Unit=line["unit"]))
    return {"ItemList": items}


def export_order(draft_after, catalogue, format="json", *, party=None, date=None, number=None, unit_names=None):
    """Return UTF-8-ready text. Input is the executed base-unit draft, never raw operations.

    External formats are spec-derived and untested live. Tally metadata is optional
    for previews. Confirm units and required fields before using any external format.
    """
    if isinstance(draft_after, dict):
        draft_after = [dict(sku=sku, qty=qty) for sku, qty in draft_after.items()]
    validate_input(dict(business={"id": "export", "industry": "trade"}, message="export",
                        catalogue=catalogue, unit_aliases={}, current=draft_after, previous=[], pending=None))
    products = {p["sku"]: p for p in catalogue}
    lines = [dict(sku=d["sku"], name=products[d["sku"]]["name"], qty=d["qty"],
                  unit=products[d["sku"]]["base_unit"]) for d in draft_after]
    if format == "csv":
        stream = StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=["sku", "name", "qty", "unit"])
        writer.writeheader()
        for line in lines:
            if any(line[k].lstrip().startswith(("=", "+", "-", "@")) for k in ("sku", "name", "unit")):
                raise ValueError("unsafe spreadsheet cell, use JSON for these values")
            writer.writerow(line)
        return stream.getvalue()
    if format == "tally":
        if not lines:
            raise ValueError("cannot create an empty sales order")
        return _tally(lines, party, date, number, {} if unit_names is None else unit_names)
    if format == "ondc":
        data = _ondc(lines)
    elif format == "einvoice":
        data = _einvoice(lines)
    elif format == "json":
        data = lines
    else:
        raise ValueError("unsupported export format")
    return json.dumps(data, ensure_ascii=False, allow_nan=False)
