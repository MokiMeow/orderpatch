"""Catalogue import. Tally and ONDC are built from published formats, not tested
against live Tally or ONDC. See docs/INTEGRATIONS.md for the supported subsets.
"""
from __future__ import annotations

import csv
from io import StringIO
import json
from pathlib import Path
import re

from orderpatch.adapters._xlsx import xlsx_rows, xml_root
from orderpatch.uqc import ALIASES, GST_UQC, unit_code
from orderpatch.validate import validate_input

MAX_BYTES = 5 * 1024 * 1024
_COLUMNS = {
    "sku": ("sku", "sku_id", "item_code", "product_code", "stock_code", "item_id", "product_id", "code", "id"),
    "name": ("name", "item_name", "product_name", "stock_item", "stock_item_name", "item", "product"),
    "aliases": ("aliases", "alias", "nicknames", "alternate_names"),
    "base_unit": ("base_unit", "base_units", "base_uom", "baseunit", "unit", "uom", "uqc", "unit_of_measure"),
    "units": ("units", "unit_sizes", "pack_sizes"),
}


def _key(label):
    return re.sub(r"[\W_]+", "_", label.strip().casefold()).strip("_")


def _object(value):
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return value


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def _aliases(value):
    if isinstance(value, str):
        return [s.strip() for s in re.split(r"[|;,]", value) if s.strip()]
    if not isinstance(value, list):
        raise ValueError("expected aliases as text or list")
    return value


def _item(sku, name, base, aliases, sizes):
    code = unit_code(base)
    units = {code: 1}
    for label, value in sizes:
        unit = unit_code(label)
        if isinstance(value, str):
            value = float(value)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("expected numeric unit size")
        if units.setdefault(unit, value) != value:
            raise ValueError(f"conflicting factors for {unit}")
    return dict(sku=sku.strip() if isinstance(sku, str) else sku,
                name=name.strip() if isinstance(name, str) else name,
                base_unit=code, aliases=_aliases(aliases), units=units)


def _plain(row):
    row = _object(row)
    return _item(row.get("sku"), row.get("name"), row.get("base_unit"), row.get("aliases", []),
                 _object(row.get("units", {})).items())


def _table(rows, columns):
    columns = _object(columns)
    if columns.keys() - _COLUMNS.keys():
        raise ValueError("unknown column override")
    rows = (row for row in rows if any(cell.strip() for cell in row))
    header = next(rows, [])
    fields = {_key(label): i for i, label in enumerate(header) if label.strip()}
    if len(fields) != sum(bool(label.strip()) for label in header):
        raise ValueError("duplicate column names")

    def index(label):
        if not isinstance(label, str) or _key(label) not in fields:
            raise ValueError(f"missing column {label}")
        return fields[_key(label)]

    selected, factor_columns = {}, []
    for field, choices in _COLUMNS.items():
        if field == "units" and isinstance(columns.get(field), dict):
            factor_columns = [(code, index(label)) for code, label in columns[field].items()]
        elif field in columns:
            selected[field] = index(columns[field])
        else:
            match = next((fields[c] for c in choices if c in fields), None)
            if match is not None:
                selected[field] = match
    if not {"sku", "name", "base_unit"} <= selected.keys():
        raise ValueError("need sku, name and base_unit columns")
    if "units" not in columns:
        for word, i in fields.items():
            if i in selected.values():
                continue
            part = re.sub(r"^(?:(?:units?|pcs|pieces)_per_|per_|units?_|size_)", "", word)
            part = re.sub(r"_(?:size|qty|factor)$", "", part)
            if part in ALIASES or part.upper() in GST_UQC:
                factor_columns.append((part, i))
    for row in rows:
        if len(row) > len(header):
            raise ValueError("extra cells in catalogue row")
        row.extend([""] * (len(header) - len(row)))
        values = {k: row[i].strip() for k, i in selected.items()}
        sizes = _object(json.loads(values.get("units") or "{}", object_pairs_hook=_unique))
        extra = [(code, row[i]) for code, i in factor_columns if row[i].strip()]
        yield _item(values["sku"], values["name"], values["base_unit"],
                    values.get("aliases", ""), [*sizes.items(), *extra])


def _tally(row):
    """Read a Tally stock master, untested on live exports. Use base units only."""
    obj = {k.upper().replace("_", "").replace(" ", ""): v for k, v in _object(row).items()}
    name = obj.get("NAME") or obj.get("@NAME")
    names = obj.get("NAME.LIST", [])
    if isinstance(names, dict):
        names = names.get("NAME", [])
    aliases = _aliases(obj.get("ALIAS", obj.get("ALIASES", []))) + _aliases(names)
    sku = obj.get("SKU") or obj.get("PARTNO") or obj.get("GUID") or name
    return _item(sku, name, obj.get("BASEUNITS", obj.get("BASEUNIT")), [a for a in aliases if a != name], [])


def _tally_xml(data):
    for node in xml_root(data).iter():
        if node.tag.split("}")[-1].upper() == "STOCKITEM":
            row = {child.tag.split("}")[-1].upper(): child.text for child in node}
            row["NAME"] = node.get("NAME") or row.get("NAME")
            row["NAME.LIST"] = [n.text for n in node.iterfind(".//{*}NAME.LIST/{*}NAME") if n.text]
            yield _tally(row)


def _stock_items(data):
    if isinstance(data, list):
        yield from data
    elif isinstance(data, dict):
        if any(_key(k) in ("baseunits", "base_units", "baseunit", "base_unit") for k in data):
            yield data
            return
        for k, v in data.items():
            if _key(k) in ("stockitem", "stockitems", "stock_items", "stock_item"):
                yield from v if isinstance(v, list) else [v]
            elif isinstance(v, (dict, list)):
                for item in v if isinstance(v, list) else [v]:
                    yield from _stock_items(item)


def _ondc(row):
    """Published ONDC item subset, untested live. Count sellable items, never net contents."""
    desc = _object(_object(row).get("descriptor"))
    return _item(row.get("id"), desc.get("name"), "PCS", row.get("aliases", []), [])


def decode_json(data):
    """Reject duplicate fields instead of silently replacing identifiers or factors."""
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("input nested too deeply") from exc


def _json_rows(data, fmt):
    obj = decode_json(data)
    if fmt == "tally" or (fmt == "json" and isinstance(obj, dict) and "items" not in obj):
        return map(_tally, _stock_items(obj))
    rows = obj.get("items") if isinstance(obj, dict) else obj
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty list of items")
    first = _object(rows[0])
    if fmt == "ondc" or "descriptor" in first:
        return map(_ondc, rows)
    if any(_key(k) in ("baseunits", "base_units", "baseunit") for k in first):
        return map(_tally, rows)
    return map(_plain, rows)


def import_catalogue(source, format=None, *, columns=None, unit_aliases=None):
    """Read a local path, bytes with format, or decoded JSON list. Return input fields.

    columns maps canonical keys to headers, with units optionally a code -> header map.
    See examples/ for supported file layouts. Tally and ONDC have no live verification.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        format = format or path.suffix.lstrip(".")
        with path.open("rb") as stream:
            source = stream.read(MAX_BYTES + 1)
    if isinstance(source, (list, dict)):
        source = json.dumps(source, ensure_ascii=False, allow_nan=False).encode("utf-8")
        format = format or "json"
    if not isinstance(source, bytes) or len(source) > MAX_BYTES:
        raise ValueError("expected catalogue bytes up to 5 MiB")
    if not isinstance(format, str):
        raise ValueError("missing catalogue format")
    fmt = format.lower()
    if columns is None:
        columns = {}
    if columns and fmt not in ("csv", "xlsx"):
        raise ValueError("column overrides require a spreadsheet")
    if fmt == "csv":
        rows = _table(csv.reader(StringIO(source.decode("utf-8-sig"), newline=""), strict=True), columns)
    elif fmt == "xlsx":
        rows = _table(xlsx_rows(source), columns)
    elif fmt in ("xml", "tally_xml") or (
            fmt == "tally" and source.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<")):
        rows = _tally_xml(source)
    elif fmt in ("json", "tally", "tally_json", "ondc"):
        rows = _json_rows(source, "tally" if fmt == "tally_json" else fmt)
    else:
        raise ValueError("unsupported catalogue format")
    try:
        catalogue = list(rows)
    except (csv.Error, RecursionError) as exc:
        raise ValueError("invalid catalogue data") from exc
    if not catalogue:
        raise ValueError("empty catalogue")
    codes = {code for item in catalogue for code in item["units"]}
    aliases = {word: code for word, code in ALIASES.items() if code in codes}
    if unit_aliases is not None:
        aliases.update({word: unit_code(code) for word, code in _object(unit_aliases).items()})
    result = dict(catalogue=catalogue, unit_aliases=aliases)
    validate_input(dict(result, business={"id": "import", "industry": "trade"},
                        message="import", current=[], previous=[], pending=None))
    return result
