import json

import pytest
from pydantic import ValidationError

from backend.app.contracts import ProfileDefinition
from backend.app.profiles.registry import ProfileRegistry


PROFILE_CASES = {
    "IMAGE_VS_IMAGE": {
        "purchase_order_number",
        "items",
        "quantities",
        "totals",
        "billing_note_number",
        "invoice_number",
        "is_tax_invoice",
        "approver_signed",
    },
    "IMAGE_VS_API": {"contract_no", "asset_id", "returned_quantity"},
    "IMAGE_TO_RECORD": {"date", "requester", "items", "quantity", "unit"},
}


def test_all_sample_profiles_load_with_their_required_fields():
    registry = ProfileRegistry()

    for profile_id, required_fields in PROFILE_CASES.items():
        profile = registry.load(profile_id)
        assert profile.profile_id.value == profile_id
        assert profile.mode.value == profile_id
        assert required_fields <= set(profile.fields)


def test_profile_definition_rejects_missing_profile_id():
    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate(
            {
                "name": "Sample Profile",
                "department": "Sample Department",
                "mode": "IMAGE_TO_RECORD",
                "input_types": ["image/png"],
                "fields": ["date"],
                "action_label": "Review sample",
            }
        )


def test_profile_definition_rejects_unsupported_mode():
    data = json.loads((ProfileRegistry().profile_directory / "image_to_record.json").read_text(encoding="utf-8"))
    data["mode"] = "UNKNOWN_MODE"

    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate(data)


def test_registry_rejects_duplicate_required_fields(tmp_path):
    data = json.loads((ProfileRegistry().profile_directory / "image_to_record.json").read_text(encoding="utf-8"))
    data["rules"][0]["required_fields"] = ["date", "requester", "date"]
    (tmp_path / "image_to_record.json").write_text(json.dumps(data), encoding="utf-8")
    registry = ProfileRegistry(tmp_path)

    with pytest.raises(ValueError, match="duplicate field"):
        registry.load("IMAGE_TO_RECORD")
