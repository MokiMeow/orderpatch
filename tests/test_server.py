from importlib.util import find_spec
from pathlib import Path
import unittest

from orderpatch.runtime import FakeBackend, new_request
from server.service import Service

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FIXTURE = FakeBackend((EXAMPLES / "reply.json").read_text(encoding="utf-8"))
REFERENCE = {"catalogue_file": "catalogue.csv"}
ORDER = dict(REFERENCE, message="River Tea 2 cartons")


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = Service(FIXTURE, EXAMPLES)

    def test_file_and_inline(self):
        imported = self.service.import_data(REFERENCE)
        self.assertEqual(imported, self.service.import_data(b'{"catalogue_file":"catalogue.csv"}'))
        self.assertEqual(imported, self.service.import_data((EXAMPLES / "catalogue.json").read_bytes()))
        self.assertEqual(imported, self.service.import_data((EXAMPLES / "catalogue.xlsx").read_bytes(), "xlsx"))
        a = self.service.propose(ORDER)
        b = self.service.propose(new_request(imported, ORDER["message"]))
        self.assertEqual(a, b)
        self.assertEqual(a["draft_after"], [{"sku": "001", "qty": 48}])
        for fmt in ("json", "csv", "tally", "ondc", "einvoice"):
            ref = self.service.export(dict(REFERENCE, draft_after=a["draft_after"]), fmt)
            inline = self.service.export(dict(imported, draft_after=b["draft_after"]), fmt)
            self.assertEqual(ref, inline)
            self.assertIn("48", ref)

    def test_invalid_reference_and_context(self):
        with self.assertRaises(ValueError):
            self.service.import_data(str(EXAMPLES / "catalogue.csv"))
        with self.assertRaises(ValueError):
            self.service.import_data(b'{"catalogue_file":"bad","catalogue_file":"catalogue.csv"}')
        for name in ("../other.json", "..\\other.json", "NUL.csv", "a:b.xml", "/x.csv", "file.py", "missing.csv",
                     "https://example.invalid/x.csv", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.service.propose(dict(ORDER, catalogue_file=name))
        with self.assertRaises(ValueError):
            self.service.propose(dict(ORDER, catalogue=[]))
        with self.assertRaises(ValueError):
            self.service.export(dict(REFERENCE, operations=[]), "json")

    def test_alias_override(self):
        out = self.service.propose(dict(ORDER, message="River Tea 2 peti", unit_aliases={"peti": "CTN"}))
        self.assertEqual(out["decision"], "apply")


@unittest.skipUnless(find_spec("fastapi") and find_spec("httpx"), "needs FastAPI and httpx")
class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_asgi(self):
        from httpx import ASGITransport, AsyncClient
        from server.app import create_app

        transport = ASGITransport(app=create_app(FIXTURE, EXAMPLES))
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            self.assertEqual((await client.get("/health")).json(), {"status": "ok", "backend": "FakeBackend"})
            response = await client.post("/v1/catalogue/import?format=csv",
                                         content=(EXAMPLES / "catalogue.csv").read_bytes())
            self.assertEqual(response.status_code, 200)
            imported = response.json()
            self.assertEqual((await client.post("/v1/catalogue/import", json=REFERENCE)).json(), imported)
            for body in (ORDER, new_request(imported, ORDER["message"])):
                response = await client.post("/v1/orders/propose", json=body)
                self.assertEqual(response.status_code, 200)
                draft = response.json()["draft_after"]
                self.assertEqual(draft, [{"sku": "001", "qty": 48}])
            for fmt in ("tally", "ondc", "einvoice", "csv", "json"):
                result = await client.post("/v1/orders/export?format=" + fmt, json=dict(REFERENCE, draft_after=draft))
                self.assertEqual(result.status_code, 200)
                self.assertIn("48", result.text)
            invalid = await client.post("/v1/orders/propose", json={"catalogue_file": "../other.csv"})
            self.assertEqual(invalid.status_code, 422)
            invalid = await client.post("/v1/orders/export?format=typo", json=REFERENCE)
            self.assertEqual(invalid.status_code, 422)

    async def test_model_error(self):
        from httpx import ASGITransport, AsyncClient
        from server.app import create_app

        transport = ASGITransport(app=create_app(FakeBackend("invalid"), EXAMPLES))
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/v1/orders/propose", json=ORDER)
            self.assertEqual(response.status_code, 502)
