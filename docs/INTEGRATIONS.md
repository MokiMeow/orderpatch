# OrderPatch integration guide

OrderPatch proposes changes to an order. A person reviews the resulting draft before the business places it. Nothing here posts an order, reserves inventory or files an invoice.

All [examples](../examples/) use invented data. The Tally and ONDC adapters are built from the published format and have not been tested against live Tally or ONDC. The GST fragment has no live IRP test. The offline tests check field mappings, arithmetic and rejected inputs. They cannot establish acceptance by a trading partner.

## 1. Distributor or FMCG team

Start with the [CSV](../examples/catalogue.csv) or [XLSX](../examples/catalogue.xlsx) in the repository root. Run this offline check before connecting a model.

```powershell
$env:PYTHONUTF8 = '1'
python -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv --fixture examples/reply.json
```

The fixture supplies a fixed reply. Expect SKU `001` with 48 pieces in `draft_after`. One carton contains 24 pieces for this SKU. The next product can have a different size. To use a running local model, omit `--fixture examples/reply.json`.

Use a text SKU column to preserve leading zeros. The first nonempty row holds the headers. Use UTF-8 CSV or the first worksheet of a plain XLSX. The reader handles shared strings and inline text. It skips formatting and rejects formulas, errors and boolean cells. Save calculated values as plain cells first. The workbook sample was read locally, with no live Excel test. File limit is 5 MiB, with 24 MiB of expanded workbook parts.

| Field | Recognized examples | What to put there |
|---|---|---|
| sku | SKU, Item Code, Product ID | Stable, unique ID |
| name | Name, Product Name, Stock Item | Name used in the stock master |
| aliases | Alias, Nicknames | Separate names with a pipe, comma or semicolon |
| base_unit | Base Unit, Unit, UOM, UQC | Unit used on the saved draft |
| units | CTN, Carton Size, Pieces per Box | Positive number of base units per pack, blank if unknown |

The importer also accepts a JSON object in a `Units` cell or a [plain JSON list](../examples/catalogue.json). The base factor is always one. Check ambiguous headers using an explicit map. A `units` map replaces automatic pack column selection. Use an empty map to disable it.

```python
from orderpatch.adapters.catalogue import import_catalogue

shop = import_catalogue("examples/catalogue.xlsx", columns={
    "sku": "Item Code", "name": "Product Name", "aliases": "Aliases",
    "base_unit": "UOM", "units": {"CTN": "Carton Size", "BOX": "BOX"}
}, unit_aliases={"peti": "CTN"})
```

For a large stock list, send the products relevant to the message plus all current, previous and pending SKUs. Keep enough alternatives for the model to spot an ambiguous name. Check the model's context limit.

<div style="page-break-after: always"></div>

## 2. ONDC seller

Export one provider's item list with stable `id` and `descriptor.name` fields. Pass the list or an object with `items`. The importer treats each listed item as one sellable piece. The weight in `quantity.unitized.measure` describes its contents. A count of two for a 500 g packet remains two packets. Stock availability does not supply an order quantity.

```python
from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order

shop = import_catalogue("examples/ondc.json")
draft = [{"sku": "tea-500", "qty": 2}]  # Example reviewed draft
print(export_order(draft, shop["catalogue"], "ondc"))
```

```json
{"order":{"items":[{"id":"tea-500","quantity":{"count":2}}]}}
```

The adapter accepts whole counts in PCS, NOS or UNT. Weight-based lines need the seller's pack mapping first. This only maps `order.items`. Your seller application still handles provider and location selection, fulfillment IDs, stock checks, pricing, the protocol envelope and signatures. Confirm variant identifiers and the version used by your network participant. No ONDC conformance run was made.

<div style="page-break-after: always"></div>

## 3. Tally user

Export stock masters as UTF-8 [XML](../examples/tally.xml) or [JSON](../examples/tally.json). The reader looks for `STOCKITEM`, the exact stock name and `BASEUNITS`. It uses SKU, part number, GUID, then name in order of availability. Keep the same identifier across exports. XML name lists and JSON aliases supply customer names. The importer uses only the base unit. For alternate packs, supply a verified conversion table through CSV or plain JSON. It does not infer a ratio from Tally's unit settings.

```python
from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order

shop = import_catalogue("examples/tally.xml")
draft = [{"sku": "tea-001", "qty": 2}]
xml = export_order(draft, shop["catalogue"], "tally", date="20261218",
                   party="Sample Stores", number="SO-1", unit_names={"NOS": "Nos"})
with open("sales-order.xml", "w", encoding="utf-8", newline="") as stream:
    stream.write(xml)
```

This produces an Import Data envelope for a Sales Order voucher with inventory entries. It matches by stock name and writes the base quantity to both `ACTUALQTY` and `BILLEDQTY`. Supply the company's exact unit symbols in `unit_names`. Omit date, party or number only for a preview.

Compare the XML with an exported voucher from a test company before attempting import. Confirm numbering, party ledger, rates, amounts, ledger allocations, godowns and batch requirements. The adapter has no accounting data for those fields. No live voucher was imported.

<div style="page-break-after: always"></div>

## 4. Government store or procurement team

Keep your stock master and approval process. Use the local Transformers backend with local weights for an offline workflow. A remote HTTP backend receives the message, catalogue and order context. Use only an approved endpoint. Store approved drafts in the existing procurement system.

```python
from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order

shop = import_catalogue("examples/catalogue.json")
draft = [{"sku": "002", "qty": 1.25}]
print(export_order(draft, shop["catalogue"], "einvoice"))
```

```json
{"ItemList":[{"SlNo":"1","PrdDesc":"Hill Rice","Qty":1.25,"Unit":"KGS"}]}
```

These are the only fields inferred from a draft. Get HSN, service status, unit prices, discounts, assessable values, tax rates, taxes and totals from the approved billing system. Have that system validate the full document against the applicable schema. This fragment cannot be filed on its own.

[The UQC table](../orderpatch/uqc.py) uses known GST codes and common spellings offline. It has no current portal verification. Local codes such as STRIP remain usable for drafts and are blocked from GST export unless explicitly mapped to a verified code. Check the unit master before filing. CSV contains SKU, name, quantity and unit. It rejects potential spreadsheet formulas in text fields. Use JSON for identifiers with such prefixes.

<div style="page-break-after: always"></div>

## 5. Developer or agent

Use Python 3.10 or later. The CLI, adapters and HTTP client need only the standard library. To try the full path without a network or model, run the distributor command or use this example.

```python
from pathlib import Path
from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.adapters.export import export_order
from orderpatch.runtime import FakeBackend, new_request, propose

shop = import_catalogue("examples/catalogue.csv")
request = new_request(shop, "River Tea 2 cartons", business={"id": "demo", "industry": "grocery"})
backend = FakeBackend(Path("examples/reply.json").read_text(encoding="utf-8"))
result = propose(request, backend)
if result["decision"] == "apply":
    print(export_order(result["draft_after"], shop["catalogue"], "csv"))
```

`propose` accepts the [canonical request](SCHEMA.md). `new_request` defaults to a local trade business, empty current and previous orders and no pending question. The result includes `decision`, `operations`, `draft_after`, `question`, `held_by_guard` and `reason`. A guard hold changes the decision to `clarify`. On clarification or rejection the original draft survives. An approved apply can become the next `current`. For a follow-up, retain the original message and supply verified candidate SKUs in `pending`. The six-field result omits candidates. Never apply a malformed model reply.

### Model options

For a running OpenAI-compatible chat endpoint, set its served name and API root. The CLI defaults to local Ollama at `http://127.0.0.1:11434/v1` and model `orderpatch`.

```powershell
python -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv --base-url http://127.0.0.1:8000/v1 --model orderpatch --constrained
python -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv --transformers ./local-model
```

The HTTP client appends `/chat/completions`. For vLLM or llama.cpp, supply the configured port and served name. Disable thinking on the server. Use `--constrained` only if the server supports the request-specific `response_format.json_schema` including a top-level `anyOf`. No silent fallback occurs. HTTP payloads were tested with an in-memory response. No live vLLM, llama.cpp or Ollama test was run.

Transformers needs PyTorch, Transformers and a chat tokenizer with local causal model weights. Loading is local only. The CLI defaults to CPU. Python callers can use `TransformersBackend(path, device="cuda")`. An untuned local base model produced incomplete replies in smoke tests. Supply weights trained for the schema.

For Ollama, place a compatible merged `orderpatch.gguf` beside [the Modelfile template](../release/Modelfile). No GGUF ships with this example. Verify its embedded chat template and context size.

```powershell
ollama create orderpatch -f release/Modelfile
python -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv
```

### Local API

Use [server requirements](../server/requirements.txt) in the serving environment. The examples assume a running model. The FastAPI transport has not been run in the offline project environment.

```powershell
python -m pip install -r server/requirements.txt
$env:ORDERPATCH_BASE_URL = 'http://127.0.0.1:11434/v1'
$env:ORDERPATCH_MODEL = 'orderpatch'
python -m uvicorn server.app:app --host 127.0.0.1 --port 8080
```

Use a second terminal for these local calls.

```powershell
$api = 'http://127.0.0.1:8080'
Invoke-RestMethod "$api/health"
$shop = Invoke-RestMethod "$api/v1/catalogue/import?format=csv" -Method Post -InFile examples/catalogue.csv -ContentType 'text/csv'
$body = @{catalogue_file='catalogue.csv'; message='River Tea 2 cartons'} | ConvertTo-Json
$result = Invoke-RestMethod "$api/v1/orders/propose" -Method Post -Body $body -ContentType 'application/json'
if ($result.decision -eq 'apply') {
    $draft = @{catalogue=$shop.catalogue; draft_after=$result.draft_after} | ConvertTo-Json -Depth 10
    Invoke-RestMethod "$api/v1/orders/export?format=csv" -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($draft)) -ContentType 'application/json'
}
```

- `GET /health` reports process status and backend class. It makes no model call.
- `POST /v1/catalogue/import` accepts raw file bytes with `?format=csv|xlsx|json|xml|tally|ondc`. Without a format, send a JSON list or a JSON object containing `catalogue_file` and optional `columns` and `unit_aliases`.
- `POST /v1/orders/propose` accepts a full canonical request or a filename and message with optional shop context, columns and unit aliases. Invalid input returns 422. Model failure or invalid output returns 502.
- `POST /v1/orders/export?format=tally|ondc|einvoice|csv|json` expects `draft_after` and either `catalogue` or `catalogue_file`. Optional Tally fields are `party`, `date`, `number` and `unit_names`. It validates draft lines but cannot prove who approved them.

File references are bare filenames in `ORDERPATCH_CATALOGUE_DIR`, defaulting to `examples`. Use a dedicated read-only folder. Uploads are parsed in memory and never saved. Set `ORDERPATCH_CONSTRAINED=1` for compatible HTTP servers. The service has no authentication or tenant isolation. Keep it on loopback or behind your own access controls.
