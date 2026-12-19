import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order
from orderpatch.core import execute
from orderpatch.runtime import new_request
from orderpatch.uqc import unit_code
from orderpatch.validate import validate_input

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CatalogueTests(unittest.TestCase):
    def test_interchangeable_samples(self):
        data = import_catalogue(EXAMPLES / "catalogue.json")
        for fmt in ("xlsx", "csv"):
            self.assertEqual(import_catalogue(EXAMPLES / ("catalogue." + fmt)), data)
        validate_input(new_request(data, "tea"))
        self.assertEqual(data["catalogue"][0]["sku"], "001")
        self.assertEqual(data["catalogue"][1]["aliases"][-1], "ಅಕ್ಕಿ")
        self.assertEqual(data["unit_aliases"]["boxes"], "BOX")
        self.assertEqual(data["unit_aliases"]["kg"], "KGS")

    def test_column_overrides_and_local_words(self):
        data = "Ref,Title,Familiar,Stocked as,Ship,Inner\n007,Ink,pen|blue,pc,40,10".encode()
        columns = {"sku": "Ref", "name": "Title", "aliases": "Familiar", "base_unit": "Stocked as",
                   "units": {"carton": "Ship", "BOX": "Inner"}}
        out = import_catalogue(data, "csv", columns=columns, unit_aliases={"peti": "carton"})
        self.assertEqual(out["catalogue"], [dict(sku="007", name="Ink", aliases=["pen", "blue"],
                                                 base_unit="PCS", units={"PCS": 1, "CTN": 40, "BOX": 10})])
        self.assertEqual(out["unit_aliases"]["peti"], "CTN")
        with self.assertRaises(ValueError):
            import_catalogue(data, "csv", columns=dict(columns, name="typo"))

    def test_pack_headers_and_unrelated_price_column(self):
        csv_data = b"SKU,Name,UOM,Unit Price,Pieces per Box,Units.CTN\nAB,Tea,pcs,150,6,24"
        item = import_catalogue(csv_data, "csv")["catalogue"][0]
        self.assertEqual(item["units"], {"PCS": 1, "BOX": 6, "CTN": 24})

    def test_json_pack_cell_and_disabled_auto_mapping(self):
        stream = StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["sku", "name", "unit", "unit sizes", "Box"])
        writer.writerow(["A", "Rice", "kg", '{"bag": 25}', 5])
        data = stream.getvalue().encode()
        auto = import_catalogue(data, "csv")
        self.assertEqual(auto["catalogue"][0]["units"], {"KGS": 1, "BAG": 25, "BOX": 5})
        base = import_catalogue(data, "csv", columns={"units": {}})
        self.assertEqual(base["catalogue"][0]["units"], {"KGS": 1})

    def test_workbook_shared_strings_sparse_rows_and_overrides(self):
        buf = BytesIO()
        with ZipFile(EXAMPLES / "catalogue.xlsx") as src, ZipFile(buf, "w") as dest:
            for name in src.namelist():
                part = src.read(name)
                if name.endswith("sheet1.xml"):
                    part = part.replace(b't="inlineStr"><is><t>001</t></is>', b't="s"><v>0</v>')
                    part = part.replace(b'<c r="E2"><v>24</v></c>', b'')
                dest.writestr(name, part)
            dest.writestr("xl/sharedStrings.xml", "<sst><si><t>009</t></si></sst>")
        data = import_catalogue(buf.getvalue(), "xlsx", columns={"units": {"PAC": "BOX"}})
        self.assertEqual(data["catalogue"][0]["sku"], "009")
        self.assertEqual(data["catalogue"][0]["units"], {"PCS": 1, "PAC": 6})

    def test_tally_equivalence_and_name_fallback(self):
        xml = import_catalogue(EXAMPLES / "tally.xml")
        self.assertEqual(xml, import_catalogue(EXAMPLES / "tally.json"))
        self.assertEqual(xml["catalogue"][0]["aliases"], ["river"])
        self.assertEqual(xml["catalogue"][0]["base_unit"], "NOS")
        obj = {"ENVELOPE": {"BODY": {"TALLYMESSAGE": [{"STOCKITEM": {"NAME": "A", "BASEUNITS": "kg"}}]}}}
        self.assertEqual(import_catalogue(obj)["catalogue"][0]["sku"], "A")

    def test_ondc_id_and_count_not_pack_weight(self):
        imported = import_catalogue(EXAMPLES / "ondc.json")
        first = imported["catalogue"][0]
        self.assertEqual(first["sku"], "tea-500")
        self.assertEqual(first["units"], {"PCS": 1})
        self.assertEqual(import_catalogue({"items": [{"id": "abc", "descriptor": {"name": "Tea"}}]},
                                          "ondc")["catalogue"][0]["name"], "Tea")

    def test_reject_bad_files_and_factors(self):
        header = b"SKU,Name,Unit,BOX\n"
        for data, fmt in [(b"junk", "xlsx"), (b"<!", "xml"), (b"<!DOCTYPE a><a/>", "xml"),
                          (b"[]", "json"), (b'[{"sku":"1","sku":"2"}]', "json"),
                          (header + b"a,A,pcs,nan", "csv"), (header + b"a,A,pcs,0", "csv"),
                          (header + b"a,A,box,2", "csv"), (header + b"a,A,kg,2\na,B,kg,1", "csv"),
                          (b"SKU,sku,name,unit\n1,2,Tea,pcs", "csv")]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                import_catalogue(data, fmt)

    def test_local_code_and_gst(self):
        self.assertEqual(unit_code("litres"), "LTR")
        item = dict(sku="H", name="Herb", base_unit="crate")
        out = import_catalogue([item])
        self.assertEqual(out["catalogue"][0]["base_unit"], "CRATE")
        with self.assertRaises(ValueError):
            export_order({"H": 2}, out["catalogue"], "einvoice")
        with self.assertRaises(ValueError):
            import_catalogue([item], unit_aliases={"bag": "UNKNOWN"})


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.imported = import_catalogue(EXAMPLES / "catalogue.csv")
        self.cat = self.imported["catalogue"]
        reply = json.loads((EXAMPLES / "reply.json").read_text(encoding="utf-8"))
        self.final = execute(new_request(self.imported, "River Tea 2 cartons"), reply).final
        self.assertEqual(self.final, {"001": 48})

    def test_csv_json_round_trip(self):
        self.cat[0]["name"] = 'Tea, "Red"\nचाय'
        self.final["002"] = 1.25
        for fmt in ("csv", "json"):
            text = export_order(self.final, self.cat, fmt)
            rows = list(csv.DictReader(StringIO(text, newline=""))) if fmt == "csv" else json.loads(text)
            self.assertEqual(rows[0]["name"], self.cat[0]["name"])
            self.assertEqual({r["sku"]: float(r["qty"]) for r in rows}, self.final)
            self.assertEqual([r["unit"] for r in rows], ["PCS", "KGS"])

    def test_tally_xml_round_trip(self):
        self.cat[0]["name"] = "Tea & <Mint>"
        xml = export_order(self.final, self.cat, "tally", date="20261218", number="SO-1", party="A & B",
                           unit_names={"PCS": "Pcs"})
        voucher = ET.fromstring(xml).find(".//VOUCHER")
        self.assertEqual(voucher.get("VCHTYPE"), "Sales Order")
        self.assertEqual(voucher.findtext("PARTYLEDGERNAME"), "A & B")
        entry = voucher.find("ALLINVENTORYENTRIES.LIST")
        self.assertEqual(entry.findtext("STOCKITEMNAME"), self.cat[0]["name"])
        self.assertEqual(entry.findtext("ACTUALQTY"), entry.findtext("BILLEDQTY"))
        qty, unit = entry.findtext("ACTUALQTY").split()
        self.assertEqual((float(qty), unit), (48, "Pcs"))

    def test_order_and_item_fragments(self):
        rows = json.loads(export_order(self.final, self.cat, "ondc"))["order"]["items"]
        self.assertEqual({r["id"]: r["quantity"]["count"] for r in rows}, self.final)
        self.assertIsInstance(rows[0]["quantity"]["count"], int)
        items = json.loads(export_order(self.final, self.cat, "einvoice"))["ItemList"]
        self.assertEqual(items, [{"SlNo": "1", "PrdDesc": "River Tea", "Qty": 48, "Unit": "PCS"}])
        with self.assertRaises(ValueError):
            export_order({"002": 2}, self.cat, "ondc")

    def test_reject_invalid_lines_and_spreadsheet_formulas(self):
        for draft in ({"missing": 3}, {"001": 1.5}, {"002": -2}, {"002": True}, {"001": float("inf")}):
            with self.assertRaises(ValueError):
                export_order(draft, self.cat, "json")
        self.cat[0]["name"] = "  =1+1"
        with self.assertRaises(ValueError):
            export_order(self.final, self.cat, "csv")
        self.assertEqual(json.loads(export_order([], self.cat, "json")), [])
