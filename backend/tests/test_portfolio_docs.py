import json
from pathlib import Path

from backend.app.services.evaluation import DEFAULT_CASES_PATH, format_evaluation_markdown, run_phase3_evaluation

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
README_PATH = REPOSITORY_ROOT / "README.md"
README_TH_PATH = REPOSITORY_ROOT / "README.th.md"
PORTFOLIO_PATH = REPOSITORY_ROOT / "DEMO_PORTFOLIO.md"
CONTRIBUTING_PATH = REPOSITORY_ROOT / "CONTRIBUTING.md"
FORBIDDEN_MARKERS = (
    "TODO",
    "192.168.",
    "100.70.",
    "100.72.",
    "100.119.",
    "100.124.",
)
STALE_BENCHMARK_MARKERS = (
    "12-case",
    "16-case",
    "20-case",
    "matched 12/12",
    "matched 16/16",
    "matched 20/20",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_readme_links_to_the_portfolio_document():
    readme = _read(README_PATH)

    assert "DEMO_PORTFOLIO.md" in readme


def test_readme_links_to_the_thai_guide():
    readme = _read(README_PATH)

    assert "README.th.md" in readme


def test_thai_guide_mirrors_the_setup_and_integration_reference():
    thai_guide = _read(README_TH_PATH)
    required_tokens = (
        "README.md",
        "DEMO_PORTFOLIO.md",
        "Preset A",
        "Preset B",
        "Preset C",
        "/api/exports/confirmed.json",
        "/api/mock-etl/purchase-orders",
        "8098",
        "3098",
    )

    assert any("\u0e00" <= character <= "\u0e7f" for character in thai_guide)
    for token in required_tokens:
        assert token in thai_guide


def test_portfolio_document_lists_every_evaluation_case_and_the_match_summary():
    cases = json.loads(DEFAULT_CASES_PATH.read_text(encoding="utf-8"))["cases"]
    portfolio = _read(PORTFOLIO_PATH)

    assert len(cases) == 22
    for case in cases:
        assert case["test_id"] in portfolio
    assert "matched 22/22" in portfolio


def test_portfolio_document_quotes_the_reproducible_benchmark_table():
    cases = json.loads(DEFAULT_CASES_PATH.read_text(encoding="utf-8"))["cases"]
    portfolio = _read(PORTFOLIO_PATH)
    table_rows = [line for line in portfolio.splitlines() if line.startswith("| EVAL-")]

    assert len(table_rows) == len(cases)
    assert all("|" in row and row.count("|") == 11 for row in table_rows)


def test_portfolio_document_matches_the_live_evaluation_summary():
    summary = run_phase3_evaluation()
    portfolio = _read(PORTFOLIO_PATH)

    assert summary["matched_count"] == 22
    assert summary["total_cases"] == 22
    assert summary["confirmed_csv_rows"] == 9
    assert summary["confirmed_json_rows"] == 9
    assert summary["unconfirmed_csv_rows"] == 0
    assert summary["unconfirmed_json_rows"] == 0
    assert f"matched {summary['matched_count']}/{summary['total_cases']}" in portfolio
    assert f"confirmed CSV rows `{summary['confirmed_csv_rows']}`" in portfolio
    assert f"unconfirmed CSV rows `{summary['unconfirmed_csv_rows']}`" in portfolio
    assert format_evaluation_markdown(summary).splitlines()[0] in portfolio


def test_contributing_guide_covers_setup_verification_and_data_safety():
    contributing = _read(CONTRIBUTING_PATH)

    for token in ("8098", "3098", "pytest", "typecheck"):
        assert token in contributing


def test_public_markdown_documents_state_the_22_case_benchmark():
    for path in (README_PATH, README_TH_PATH, PORTFOLIO_PATH):
        text = _read(path)

        assert "matched 22/22" in text
    assert "22-case" in _read(CONTRIBUTING_PATH)


def test_public_markdown_documents_hold_no_stale_benchmark_counts():
    for path in (README_PATH, README_TH_PATH, PORTFOLIO_PATH, CONTRIBUTING_PATH):
        text = _read(path)

        for marker in STALE_BENCHMARK_MARKERS:
            assert marker not in text


def test_public_documents_document_the_agentic_routes_and_workflows():
    required_tokens = (
        "/api/agent/triage",
        "/api/inspections/{id}/copilot",
        "/api/inspections/{id}/draft-memo",
        "/api/profiles/{profile_id}/synthesize",
        "/api/profiles/{profile_id}/learn-corrections",
        "ai_policies",
        "Smart Agent Dropzone",
        "Agent Step Trace",
        "anomalies",
        "Cross-Document Root-Cause Analyst",
        "Prompt-to-Profile Generator",
        "Learn from Past Corrections",
        "Chronological Anomaly Reasoning",
        "3-Line Executive Risk Brief",
    )
    for path in (README_PATH, README_TH_PATH, PORTFOLIO_PATH):
        text = _read(path)

        for token in required_tokens:
            assert token in text


def test_public_documents_document_the_exports_route():
    for path in (README_PATH, README_TH_PATH, PORTFOLIO_PATH):
        text = _read(path)

        assert "/exports" in text


def test_public_documents_describe_the_info_tooltip_and_review_sub_views():
    for path in (README_PATH, README_TH_PATH, PORTFOLIO_PATH):
        text = _read(path)

        assert "InfoTooltip" in text
        assert "Summary & Confirm" in text


def test_public_documents_hold_no_private_markers():
    for path in (
        README_PATH,
        README_TH_PATH,
        PORTFOLIO_PATH,
        CONTRIBUTING_PATH,
        REPOSITORY_ROOT / "frontend" / "next.config.mjs",
        REPOSITORY_ROOT / "frontend" / ".env.example",
    ):
        text = _read(path)

        for marker in FORBIDDEN_MARKERS:
            assert marker not in text
