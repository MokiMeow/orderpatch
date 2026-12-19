"""Read the first worksheet of a simple OOXML workbook. No live Excel test."""
from io import BytesIO
import posixpath
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile
from zlib import error as ZlibError


def xml_root(data):
    # Read only UTF-8 XML without DTDs, including in workbook parts.
    if b"\x00" in data or b"<!DOCTYPE" in data:
        raise ValueError("expected UTF-8 XML without DTDs")
    try:
        return ET.fromstring(data.decode("utf-8-sig"))
    except ET.ParseError as exc:
        raise ValueError("invalid XML") from exc


def _strings(node):
    return "".join(t.text or "" for t in node.iterfind(".//{*}t"))


def _rows(book):
    if sum(entry.file_size for entry in book.infolist()) > 24 * 1024 * 1024:
        raise ValueError("workbook too large")
    sheet = xml_root(book.read("xl/workbook.xml")).find("{*}sheets/{*}sheet")
    if sheet is None:
        raise ValueError("missing worksheet")
    rel_id = next((v for k, v in sheet.attrib.items() if k.endswith("}id")), None)
    rels = xml_root(book.read("xl/_rels/workbook.xml.rels"))
    targets = {r.get("Id"): r.attrib["Target"] for r in rels if r.get("TargetMode") != "External"}
    path = posixpath.normpath(posixpath.join("/xl", targets[rel_id])).lstrip("/")
    strings = []
    if "xl/sharedStrings.xml" in book.namelist():
        strings = [_strings(si) for si in xml_root(book.read("xl/sharedStrings.xml")).findall("{*}si")]
    for row in xml_root(book.read(path)).iterfind("{*}sheetData/{*}row"):
        values = []
        for cell in row.findall("{*}c"):
            if cell.find("{*}f") is not None or cell.get("t") in ("e", "b"):
                raise ValueError("use plain text or numeric cells, no formulas, errors or booleans")
            if "r" in cell.attrib:
                letters = re.fullmatch(r"([A-Z]{1,3})[0-9]+", cell.attrib["r"])
                if not letters:
                    raise ValueError("invalid cell address")
                index = 0
                for char in letters[1]:
                    index = index * 26 + ord(char) - 64
                if not len(values) < index <= 512:
                    raise ValueError("unordered cells or more than 512 columns")
                values.extend([""] * (index - len(values) - 1))
            value = cell.findtext("{*}v", "")
            if cell.get("t") == "s":
                if not value.isdecimal():
                    raise ValueError("invalid shared string index")
                value = strings[int(value)]
            elif cell.get("t") == "inlineStr":
                value = _strings(cell)
            values.append(value)
        yield values


def xlsx_rows(data):
    try:
        with ZipFile(BytesIO(data)) as book:
            yield from _rows(book)
    except (BadZipFile, KeyError, IndexError, RuntimeError, ZlibError, EOFError) as exc:
        raise ValueError("invalid or unsupported XLSX workbook") from exc
