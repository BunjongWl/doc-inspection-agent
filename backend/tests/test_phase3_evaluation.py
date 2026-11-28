import json
import sqlite3
from pathlib import Path

import pytest

from backend.app.services.evaluation import DEFAULT_CASES_PATH, format_evaluation_markdown, run_phase3_evaluation

EXPECTED_TEST_IDS = [
    "EVAL-BILL-01",
    "EVAL-BILL-02",
    "EVAL-BILL-03",
    "EVAL-BILL-04",
    "EVAL-BILL-05",
    "EVAL-BILL-06",
    "EVAL-API-01",
    "EVAL-API-02",
    "EVAL-API-03",
    "EVAL-REC-01",
    "EVAL-REC-02",
    "EVAL-ERR-01",
    "EVAL-AGT-01",
    "EVAL-AGT-02",
    "EVAL-AGT-03",
    "EVAL-AGT-04",
    "EVAL-AGT-05",
    "EVAL-AGT-06",
    "EVAL-AGT-07",
    "EVAL-AGT-08",
    "EVAL-AGT-09",
    "EVAL-AGT-10",
]
DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "inspection.sqlite3"


def _database_state(path: Path) -> dict:
    if not path.is_file():
        return {"exists": False, "rows": 0}
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute("SELECT COUNT(*) FROM inspections").fetchone()[0]
    finally:
        connection.close()
    return {"exists": True, "rows": rows}


@pytest.fixture(scope="module")
def default_database_state():
    return _database_state(DEFAULT_DATABASE_PATH)


@pytest.fixture(scope="module")
def summary(default_database_state):
    return run_phase3_evaluation()


def test_dataset_defines_twenty_two_unique_synthetic_cases():
    payload = json.loads(DEFAULT_CASES_PATH.read_text(encoding="utf-8"))
    cases = payload["cases"]

    assert len(cases) == 22
    assert [case["test_id"] for case in cases] == EXPECTED_TEST_IDS
    assert len({case["test_id"] for case in cases}) == 22
    assert sum(1 for case in cases if case["expect_in_csv"]) == 9
    assert all(
        case["mode"]
        in {
            "IMAGE_VS_IMAGE",
            "IMAGE_VS_API",
            "IMAGE_TO_RECORD",
            "AGENT_TRIAGE",
            "AGENT_POLICY",
            "AGENT_ANOMALY",
            "AGENT_COPILOT",
            "AGENT_ROOT_CAUSE",
            "AGENT_CHRONO",
            "AGENT_SYNTHESIS",
            "AGENT_LEARN",
        }
        for case in cases
    )
    serialized = json.dumps(payload)
    for forbidden in ("http://", "https://", "password", "secret", "api_key"):
        assert forbidden not in serialized.lower()


def test_evaluation_matches_all_twenty_two_cases(summary):
    assert summary["matched_count"] == 22
    assert summary["total_cases"] == 22
    assert summary["confirmed_csv_rows"] == 9
    assert summary["confirmed_json_rows"] == 9
    assert summary["unconfirmed_csv_rows"] == 0
    assert summary["unconfirmed_json_rows"] == 0
    assert summary["cases_path"] == str(DEFAULT_CASES_PATH)
    assert all(row["matched"] for row in summary["cases"])
    assert all(row["latency_sec"] >= 0 for row in summary["cases"])
    assert all(row["check_matches"] != "0/0" for row in summary["cases"] if row["actual_http_status"] == 200)


def test_evaluation_records_expected_csv_membership_per_case(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    for test_id in (
        "EVAL-BILL-01",
        "EVAL-BILL-03",
        "EVAL-BILL-05",
        "EVAL-API-01",
        "EVAL-REC-01",
        "EVAL-REC-02",
        "EVAL-AGT-01",
        "EVAL-AGT-04",
        "EVAL-AGT-08",
    ):
        assert by_id[test_id]["in_csv"] is True
    for test_id in (
        "EVAL-BILL-02",
        "EVAL-BILL-04",
        "EVAL-BILL-06",
        "EVAL-API-02",
        "EVAL-API-03",
        "EVAL-ERR-01",
        "EVAL-AGT-02",
        "EVAL-AGT-03",
        "EVAL-AGT-05",
        "EVAL-AGT-06",
        "EVAL-AGT-07",
        "EVAL-AGT-09",
        "EVAL-AGT-10",
    ):
        assert by_id[test_id]["in_csv"] is False
    for row in summary["cases"]:
        assert row["in_json"] is row["expect_in_csv"]
        assert row["in_json"] is row["in_csv"]


def test_evaluation_proves_the_agentic_workflows_end_to_end(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    triage = by_id["EVAL-AGT-01"]
    assert triage["follow_up"]["detected_profile_id"] == "IMAGE_VS_IMAGE"
    assert triage["follow_up"]["auto_lookup_used"] is True
    assert triage["follow_up"]["confirm_overall_status"] == "CONFIRMED"

    policy = by_id["EVAL-AGT-02"]
    assert policy["checks"]["ai_policy_1"] == "FAIL"
    assert policy["checks"]["ai_policy_2"] == "PASS"
    assert policy["follow_up"]["premature_confirm_status"] == 409

    anomaly = by_id["EVAL-AGT-03"]
    assert "check_duplicate_history_tool" in anomaly["follow_up"]["agent_step_tools"]
    assert "duplicate_document_history" in anomaly["follow_up"]["anomaly_codes"]
    assert anomaly["follow_up"]["draft_memo_status"] == 200
    assert anomaly["follow_up"]["draft_memo_body_chars"] > 0

    copilot = by_id["EVAL-AGT-04"]
    assert copilot["follow_up"]["copilot_status"] == 200
    assert copilot["follow_up"]["copilot_answer_chars"] > 0
    assert copilot["follow_up"]["copilot_last_event"] == "agent_copilot"
    assert "check_duplicate_history_tool" in copilot["follow_up"]["copilot_tools_used"]
    assert copilot["follow_up"]["confirm_overall_status"] == "CONFIRMED"


def test_evaluation_proves_root_cause_and_chronological_reasoning(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    root_cause = by_id["EVAL-AGT-05"]
    assert "investigate_root_causes_tool" in root_cause["follow_up"]["agent_step_tools"]
    assert "cross_doc_root_cause" in root_cause["follow_up"]["anomaly_codes"]
    assert "450.00" in root_cause["follow_up"]["anomaly_detail"]
    assert root_cause["follow_up"]["risk_level"] == "HIGH"
    assert root_cause["follow_up"]["executive_brief_line_count"] == 3
    assert root_cause["follow_up"]["draft_memo_status"] == 200
    assert root_cause["follow_up"]["draft_memo_body_chars"] > 0

    chronology = by_id["EVAL-AGT-06"]
    assert "chronological_order_violation" in chronology["follow_up"]["anomaly_codes"]
    assert "2026-11-05" in chronology["follow_up"]["anomaly_detail"]
    assert "2026-11-12" in chronology["follow_up"]["anomaly_detail"]
    assert chronology["follow_up"]["risk_level"] == "HIGH"
    assert chronology["follow_up"]["executive_brief_line_count"] == 3


def test_evaluation_proves_prompt_synthesis_and_audit_learning(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    synthesis = by_id["EVAL-AGT-07"]
    assert synthesis["follow_up"]["synthesis_status"] == 200
    assert synthesis["follow_up"]["synthesis_policy_count"] >= 2
    assert synthesis["follow_up"]["synthesis_save_status"] == 200
    assert synthesis["checks"]["ai_policy_1"] == "FAIL"
    assert synthesis["checks"]["ai_policy_2"] == "FAIL"
    assert synthesis["follow_up"]["premature_confirm_status"] == 409

    learning = by_id["EVAL-AGT-08"]
    assert learning["follow_up"]["learning_seed_status"] == "NEEDS_REVIEW"
    assert learning["follow_up"]["learning_edit_statuses"] == [200, 200]
    assert learning["follow_up"]["learning_edit_count"] >= 2
    assert learning["follow_up"]["learning_suggestion_count"] >= 1
    assert learning["follow_up"]["learning_alias_count"] >= 1
    assert learning["follow_up"]["learning_profile_save_status"] == 200
    assert learning["follow_up"]["confirm_overall_status"] == "CONFIRMED"


def test_evaluation_proves_the_thai_agentic_flows(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    thai_root_cause = by_id["EVAL-AGT-09"]
    assert thai_root_cause["follow_up"]["thai_brief"] is True
    assert thai_root_cause["follow_up"]["thai_anomalies"] is True
    assert thai_root_cause["follow_up"]["thai_agent_steps"] is True
    assert thai_root_cause["follow_up"]["thai_checklist"] is True
    assert "cross_doc_root_cause" in thai_root_cause["follow_up"]["anomaly_codes"]
    assert "450.00" in thai_root_cause["follow_up"]["anomaly_detail"]
    assert thai_root_cause["follow_up"]["memo_thai"] is True
    assert thai_root_cause["follow_up"]["copilot_thai"] is True

    thai_synthesis = by_id["EVAL-AGT-10"]
    assert thai_synthesis["follow_up"]["synthesis_policies_thai"] is True
    assert thai_synthesis["follow_up"]["synthesis_policy_count"] == 3
    assert thai_synthesis["follow_up"]["synthesis_save_status"] == 200
    assert thai_synthesis["follow_up"]["thai_checklist"] is True
    assert thai_synthesis["checks"]["ai_policy_1"] == "FAIL"
    assert thai_synthesis["follow_up"]["premature_confirm_status"] == 409


def test_thai_cases_declare_a_thai_locale_and_prompt():
    payload = json.loads(DEFAULT_CASES_PATH.read_text(encoding="utf-8"))
    by_id = {case["test_id"]: case for case in payload["cases"]}

    assert by_id["EVAL-AGT-09"]["inspection_locale"] == "th"
    assert by_id["EVAL-AGT-10"]["synthesis_locale"] == "th"
    assert by_id["EVAL-AGT-10"]["stage_locale"] == "th"
    assert any("\u0e00" <= character <= "\u0e7f" for character in by_id["EVAL-AGT-10"]["synthesis_prompt"])
    assert by_id["EVAL-AGT-09"]["expect_in_csv"] is False
    assert by_id["EVAL-AGT-10"]["expect_in_csv"] is False


def test_evaluation_proves_premature_confirmation_is_refused(summary):
    by_id = {row["test_id"]: row for row in summary["cases"]}

    assert by_id["EVAL-BILL-03"]["follow_up"]["premature_confirm_status"] == 409
    assert by_id["EVAL-BILL-03"]["follow_up"]["recheck_overall_status"] == "READY_TO_APPROVE"
    assert by_id["EVAL-BILL-03"]["follow_up"]["confirm_overall_status"] == "CONFIRMED"
    assert by_id["EVAL-REC-02"]["follow_up"]["premature_confirm_status"] == 409
    assert by_id["EVAL-REC-02"]["follow_up"]["recheck_overall_status"] == "READY_TO_APPROVE"
    assert by_id["EVAL-REC-02"]["follow_up"]["confirm_overall_status"] == "CONFIRMED"


def test_evaluation_rejects_corrupt_pdf_without_staging_a_record(summary):
    error_row = next(row for row in summary["cases"] if row["test_id"] == "EVAL-ERR-01")

    assert error_row["actual_http_status"] == 400
    assert error_row["inspection_id"] is None


def test_markdown_report_lists_every_case_and_the_match_summary(summary):
    markdown = format_evaluation_markdown(summary)
    table_rows = [line for line in markdown.splitlines() if line.startswith("| EVAL-")]

    assert len(table_rows) == 22
    for test_id in EXPECTED_TEST_IDS:
        assert test_id in markdown
    assert "matched 22/22" in markdown
    assert "confirmed CSV rows 9" in markdown


def test_evaluation_uses_an_isolated_temporary_database(summary, default_database_state):
    temporary_database = Path(summary["database_path"])

    assert temporary_database.name == "inspection.sqlite3"
    assert temporary_database != DEFAULT_DATABASE_PATH
    assert not temporary_database.exists()
    assert _database_state(DEFAULT_DATABASE_PATH) == default_database_state
