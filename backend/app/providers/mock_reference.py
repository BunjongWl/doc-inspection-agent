import json
from pathlib import Path
from typing import Any


class ReferenceUnavailable(ValueError):
    pass


class MockReferenceProvider:
    def __init__(self, fixture_path: str | Path | None = None):
        default_path = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "image_vs_api.json"
        self.fixture_path = Path(fixture_path) if fixture_path is not None else default_path

    def lookup(self, contract_no: str) -> dict[str, Any] | None:
        if not contract_no:
            raise ValueError("contract_no is required for reference lookup")
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        if contract_no in data.get("unavailable_contracts", []):
            raise ReferenceUnavailable("mock reference provider is unavailable")
        reference = data.get("references", {}).get(contract_no)
        return dict(reference) if reference is not None else None
