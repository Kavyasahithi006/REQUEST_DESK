import json

import pytest

from app.config import Settings
from app.evaluation.live import LiveEvaluationError, validate_live_environment
from app.evaluation.models import CaseResult, EvaluationSummary
from app.evaluation.report import write_evaluation_reports
from app.evaluation.runner import load_golden_set, run_evaluation


GOLDEN_SET = "tests/fixtures/golden_requests.jsonl"


def test_golden_set_exceeds_minimum_count() -> None:
    cases = load_golden_set(__import__("pathlib").Path(GOLDEN_SET))

    assert len(cases) >= 30


def test_evaluation_reports_all_required_metrics() -> None:
    _, summary = run_evaluation(__import__("pathlib").Path(GOLDEN_SET))

    assert isinstance(summary, EvaluationSummary)
    assert summary.case_count == 36
    assert 0 <= summary.retrieval_hit_rate <= 1
    assert 0 <= summary.groundedness_rate <= 1
    assert 0 <= summary.tool_call_accuracy <= 1
    assert 0 <= summary.task_success_rate <= 1
    assert summary.latency_median_ms >= 0
    assert summary.latency_p95_ms >= summary.latency_median_ms
    assert summary.estimated_cost_usd >= 0
    assert summary.approval_override_rate is not None


def test_live_mode_rejects_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")

    with pytest.raises(LiveEvaluationError, match="prohibited in CI"):
        validate_live_environment(Settings(_env_file=None))


def test_live_mode_reports_missing_primary_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    with pytest.raises(LiveEvaluationError, match="ANTHROPIC_API_KEY"):
        validate_live_environment(Settings(_env_file=None, primary_model_provider="anthropic", anthropic_api_key=None))


def test_evaluation_writes_json_and_markdown_reports(tmp_path) -> None:
    result = CaseResult(
        case_id="case-1",
        expected_decision="needs_human_review",
        actual_decision="needs_human_review",
        pass_=True,
        failure_reason=None,
        retrieval_hit=True,
        groundedness=True,
        tool_accuracy=True,
        task_success=True,
        latency_ms=12.5,
        estimated_cost_usd=0,
        approval_override=None,
        model_names=("deterministic-eval",),
    )
    summary = EvaluationSummary(
        case_count=36,
        retrieval_hit_rate=1,
        groundedness_rate=1,
        tool_call_accuracy=1,
        task_success_rate=1,
        latency_median_ms=10,
        latency_p95_ms=20,
        estimated_cost_usd=0,
        approval_override_rate=0,
        approval_override_numerator=0,
        approval_override_denominator=5,
        human_decisions_simulated=True,
    )

    json_path, markdown_path = write_evaluation_reports(
        tmp_path,
        "offline",
        ("deterministic-eval",),
        ("deterministic-fake",),
        "Offline: $0.00",
        (result,),
        summary,
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["mode"] == "offline"
    assert payload["cases"][0]["pass"] is True
    assert payload["summary"]["approval_override_numerator"] == 0
    assert "Approval override rate" in markdown_path.read_text(encoding="utf-8")


def test_evaluation_output_is_reproducible_shape() -> None:
    first_results, first_summary = run_evaluation(__import__("pathlib").Path(GOLDEN_SET))
    second_results, second_summary = run_evaluation(__import__("pathlib").Path(GOLDEN_SET))

    assert [item.case_id for item in first_results] == [item.case_id for item in second_results]
    assert first_summary.case_count == second_summary.case_count
