"""Application services shared with offline tests. No network access for file imports."""
from pathlib import Path, PureWindowsPath

from orderpatch.adapters.catalogue import decode_json, import_catalogue
from orderpatch.adapters.export import export_order
from orderpatch.runtime import new_request, propose

MEDIA = {"csv": "text/csv", "tally": "application/xml", "json": "application/json",
         "ondc": "application/json", "einvoice": "application/json"}


class Service:
    def __init__(self, backend, catalogue_dir):
        self.backend = backend
        self.catalogue_dir = Path(catalogue_dir).resolve()

    def _file(self, name):
        if (not isinstance(name, str) or any(c in name for c in "/\\:\0")
                or PureWindowsPath(name).is_reserved()
                or Path(name).suffix.lower() not in {".csv", ".xlsx", ".xml", ".json"}):
            raise ValueError("expected a catalogue filename")
        try:
            path = (self.catalogue_dir / name).resolve(strict=True)
        except (RuntimeError, OSError) as exc:
            raise ValueError("catalogue file unavailable") from exc
        if path.parent != self.catalogue_dir or not path.is_file():
            raise ValueError("catalogue file unavailable")
        return path

    def import_data(self, body, format=None):
        """Import raw upload bytes, a JSON list or a JSON file reference."""
        if isinstance(body, bytes) and format is None:
            body = decode_json(body)
        if isinstance(body, dict) and "catalogue_file" in body:
            if body.keys() - {"catalogue_file", "columns", "unit_aliases"}:
                raise ValueError("unexpected file import field")
            return import_catalogue(self._file(body["catalogue_file"]), format,
                                    columns=body.get("columns"), unit_aliases=body.get("unit_aliases"))
        if not isinstance(body, (bytes, list, dict)):
            raise ValueError("expected catalogue bytes, items or a file reference")
        return import_catalogue(body, format)

    def propose(self, body):
        if "catalogue_file" in body:
            context = body.copy()
            source = {key: context.pop(key) for key in ("catalogue_file", "columns", "unit_aliases")
                      if key in context}
            body = new_request(self.import_data(source), context.pop("message", None), **context)
        return propose(body, self.backend)

    def export(self, body, format):
        if format not in MEDIA or "draft_after" not in body:
            raise ValueError("expected a supported format and draft_after")
        if "catalogue_file" in body:
            if "catalogue" in body:
                raise ValueError("choose one catalogue source")
            source = {key: body[key] for key in ("catalogue_file", "columns") if key in body}
            catalogue = self.import_data(source)["catalogue"]
        else:
            catalogue = body.get("catalogue")
        metadata = {k: body[k] for k in ("party", "date", "number", "unit_names") if k in body}
        return export_order(body["draft_after"], catalogue, format, **metadata)
