import json
from pathlib import Path

from app.evaluation.models import CaseResult, EvaluationSummary


def write_evaluation_reports(
    reports_dir: Path,
    mode: str,
    model_names: tuple[str, ...],
    provider_names: tuple[str, ...],
    cost_assumptions: str,
    results: tuple[CaseResult, ...],
    summary: EvaluationSummary,
) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "eval_latest.json"
    markdown_path = reports_dir / "eval_latest.md"

    payload = {
        "mode": mode,
        "provider_names": list(provider_names),
        "model_names": list(model_names),
        "cost_assumptions": cost_assumptions,
        "human_decisions_simulated": summary.human_decisions_simulated,
        "summary": summary.model_dump(by_alias=True),
        "cases": [result.model_dump(by_alias=True) for result in results],
    }
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    approval_rate = "N/A" if summary.approval_override_rate is None else f"{summary.approval_override_rate:.3f}"
    lines = [
        "# Evaluation Report",
        "",
        f"- Mode: `{mode}`",
        f"- Providers: {', '.join(provider_names) if provider_names else 'none'}",
        f"- Models: {', '.join(model_names) if model_names else 'deterministic-eval'}",
        f"- Human decisions simulated: `{'yes' if summary.human_decisions_simulated else 'no'}`",
        f"- Cost assumptions: {cost_assumptions}",
        "",
        "## Summary",
        "",
        f"- Cases: {summary.case_count}",
        f"- Retrieval hit rate: {summary.retrieval_hit_rate:.3f}",
        f"- Groundedness: {summary.groundedness_rate:.3f}",
        f"- Tool-call accuracy: {summary.tool_call_accuracy:.3f}",
        f"- Task success: {summary.task_success_rate:.3f}",
        f"- Latency median: {summary.latency_median_ms:.3f} ms",
        f"- Latency p95: {summary.latency_p95_ms:.3f} ms",
        f"- Estimated cost: ${summary.estimated_cost_usd:.6f}",
        f"- Approval override rate: {approval_rate} ({summary.approval_override_numerator}/{summary.approval_override_denominator})",
        "",
        "## Per-case results",
        "",
        "| ID | Expected | Actual | Pass | Failure reason |",
        "| --- | --- | --- | --- | --- |",
    ]
    for result in results:
        reason = result.failure_reason or ""
        lines.append(
            f"| {result.case_id} | {result.expected_decision} | {result.actual_decision} | {'PASS' if result.pass_ else 'FAIL'} | {reason} |"
        )
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, markdown_path
