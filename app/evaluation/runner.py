import argparse
import json
import re
import time
from pathlib import Path
from statistics import median
from uuid import uuid4

from app.config import Settings
from app.evaluation.fakes import services_for_case
from app.evaluation.live import LiveEvaluationError, create_live_services
from app.evaluation.models import CaseResult, EvaluationSummary, GoldenCase
from app.evaluation.report import write_evaluation_reports
from app.graph.postgres import postgres_workflow_checkpointer
from app.graph.state import RequestGraphState, WorkflowStatus
from app.graph.workflow import build_request_graph, invoke_request_graph, resume_request_graph


_ORDER_ID = re.compile(r"\bORD[-_]?[A-Z0-9-]+\b", re.IGNORECASE)
_AMOUNT = re.compile(r"(?:\$|usd\s*)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)", re.IGNORECASE)


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * percentile_value)))
    return ordered[index]


def load_golden_set(path: Path) -> tuple[GoldenCase, ...]:
    cases: list[GoldenCase] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                cases.append(GoldenCase.model_validate_json(line))
    if len(cases) < 30:
        raise ValueError("Golden set must contain at least 30 cases")
    return tuple(cases)


def _expected_tool_calls(case: GoldenCase, requires_approval: bool) -> list[str]:
    expected: list[str] = []
    if case.expected_request_type == "refund" and _ORDER_ID.search(case.text):
        expected.append("get_order_status")
    if case.expected_request_type == "purchase" and _AMOUNT.search(case.text):
        expected.append("check_budget")
    if (
        requires_approval
        and case.human_decision == "approve"
        and case.grounding_mode != "always_bad"
        and case.expected_request_type in ("refund", "purchase")
    ):
        expected.append("create_ticket")
    return expected


def _expected_decision(case: GoldenCase) -> str:
    if case.expect_tool_failure:
        return "dead_letter"
    if case.grounding_mode == "always_bad":
        return "escalated"
    if case.human_decision == "reject":
        return "deny"
    if case.human_decision == "approve":
        return "approve"
    if case.expected_approval:
        return "needs_human_review"
    if case.expected_request_type == "ambiguous":
        return "unable_to_decide"
    return "approve"


def _actual_decision(result: RequestGraphState) -> str:
    if result.grounding_escalated:
        return "escalated"
    if result.dlq_record_id is not None:
        return "dead_letter"
    if result.final_response is not None:
        return result.final_response.decision.value
    if result.status == WorkflowStatus.PENDING_APPROVAL:
        return "needs_human_review"
    if result.status in (WorkflowStatus.FAILED, WorkflowStatus.DEAD_LETTER, WorkflowStatus.MAX_STEPS_EXCEEDED):
        return "unable_to_decide"
    if result.agent_recommendation is not None:
        return result.agent_recommendation.value
    return "unable_to_decide"


def _failure_reason(case: GoldenCase, result: RequestGraphState, retrieval_hit: bool, groundedness: bool, tool_accuracy: bool, workflow_match: bool) -> str | None:
    failures: list[str] = []
    if not retrieval_hit:
        failures.append("retrieval missed the expected policy chunk")
    if not groundedness and not case.expect_tool_failure and case.grounding_mode != "always_bad":
        failures.append("decision grounding check failed")
    if not tool_accuracy:
        failures.append("tool selection or evidence call sequence was inaccurate")
    if not workflow_match:
        failures.append(f"workflow ended in {result.status.value}, not the expected outcome")
    actual_type = result.interpretation.request_type.value if result.interpretation else "ambiguous"
    if case.expected_request_type != actual_type:
        failures.append("request type classification differed from the golden expectation")
    actual_risk = result.interpretation.risk_level.value if result.interpretation else "unknown"
    if case.expected_risk != actual_risk:
        failures.append("risk classification differed from the golden expectation")
    expected_decision = _expected_decision(case)
    actual_decision = _actual_decision(result)
    if case.expect_tool_failure and (not result.dlq_record_id or result.status != WorkflowStatus.FAILED):
        failures.append("expected dead_letter result with a recorded DLQ ID")
    elif case.grounding_mode == "always_bad" and not result.grounding_escalated:
        failures.append("expected regenerate-then-escalate")
    elif expected_decision != actual_decision:
        failures.append(f"decision differed: expected {expected_decision}, actual {actual_decision}")
    return "; ".join(failures) or None


def evaluate_case(case: GoldenCase, checkpointer: object, mode: str, settings: Settings) -> CaseResult:
    started = time.perf_counter()

    if mode == "live":
        services = create_live_services(settings, failing_tool=case.expected_tool if case.expect_tool_failure else None)
        tools = services.tools
        dead_letters = services.dead_letter_writer
    else:
        services, tools, dead_letters_object = services_for_case(case)
        dead_letters = dead_letters_object

    graph = build_request_graph(checkpointer, services)
    request_id = str(uuid4())
    state = RequestGraphState(
        request_id=request_id,
        thread_id=request_id,
        user_id="golden-set",
        request_text=case.text,
        max_steps=12,
    )
    result = invoke_request_graph(graph, state)

    was_interrupted = result.status == WorkflowStatus.PENDING_APPROVAL
    if was_interrupted and case.human_decision is not None:
        action = "approve" if case.human_decision == "approve" else "reject"
        result = resume_request_graph(
            graph,
            request_id,
            action,
            subject="golden-evaluation",
            comment=f"Human decision simulated: {case.human_decision}",
        )

    interpretation = result.interpretation
    type_match = interpretation is not None and interpretation.request_type.value == case.expected_request_type
    risk_match = interpretation is not None and interpretation.risk_level.value == case.expected_risk
    approval_match = interpretation is not None and interpretation.requires_approval == case.expected_approval

    retrieved_ids = {item.chunk.chunk_id for item in result.retrieved_citations}
    retrieval_hit = case.expected_policy_chunk is not None and case.expected_policy_chunk in retrieved_ids
    groundedness = result.validation_verdict is not None and result.validation_verdict.status.value == "grounded"

    tool_calls = getattr(tools, "calls", [])
    expected_calls = _expected_tool_calls(case, case.expected_approval)
    tool_accuracy = tool_calls == expected_calls

    dead_letters_recorded = getattr(dead_letters, "records", [])
    if case.expect_tool_failure:
        workflow_match = result.status == WorkflowStatus.FAILED and (
            bool(dead_letters_recorded) or result.dlq_record_id is not None
        )
    elif case.human_decision == "reject" and was_interrupted:
        workflow_match = result.status == WorkflowStatus.REJECTED
    elif case.grounding_mode == "always_bad":
        workflow_match = result.grounding_escalated and result.final_response is not None
    else:
        workflow_match = result.status == WorkflowStatus.COMPLETED

    if case.expect_tool_failure:
        task_success = type_match and risk_match and approval_match and retrieval_hit and tool_accuracy and workflow_match
    elif case.grounding_mode == "always_bad":
        task_success = type_match and risk_match and approval_match and retrieval_hit and tool_accuracy and workflow_match
    else:
        task_success = type_match and risk_match and approval_match and retrieval_hit and groundedness and tool_accuracy and workflow_match
    actual_decision = _actual_decision(result)
    expected_decision = _expected_decision(case)
    task_success = task_success and actual_decision == expected_decision

    approval_override: bool | None = None
    if was_interrupted and case.human_decision is not None and result.agent_recommendation is not None:
        agent_decision = case.agent_decision or result.agent_recommendation.value
        human_decision = "deny" if case.human_decision == "reject" else case.human_decision
        approval_override = human_decision != agent_decision

    elapsed_ms = (time.perf_counter() - started) * 1000
    input_tokens = sum(int(item.get("input_tokens", 0)) for item in result.model_usage)
    output_tokens = sum(int(item.get("output_tokens", 0)) for item in result.model_usage)
    estimated_cost = (
        input_tokens / 1000 * settings.evaluation_cost_per_1k_input_tokens_usd
        + output_tokens / 1000 * settings.evaluation_cost_per_1k_output_tokens_usd
    )
    model_names = tuple(sorted({str(item.get("model", "unknown")) for item in result.model_usage}))

    failure_reason = _failure_reason(case, result, retrieval_hit, groundedness, tool_accuracy, workflow_match)

    return CaseResult(
        case_id=case.case_id,
        expected_decision=expected_decision,
        actual_decision=actual_decision,
        pass_=task_success,
        failure_reason=failure_reason,
        retrieval_hit=retrieval_hit,
        groundedness=groundedness,
        tool_accuracy=tool_accuracy,
        task_success=task_success,
        latency_ms=elapsed_ms,
        estimated_cost_usd=estimated_cost,
        approval_override=approval_override,
        model_names=model_names,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def summarize(results: tuple[CaseResult, ...]) -> EvaluationSummary:
    count = len(results)
    overrides = [result.approval_override for result in results if result.approval_override is not None]
    latencies = [result.latency_ms for result in results]
    numerator = sum(bool(value) for value in overrides)
    denominator = len(overrides)
    return EvaluationSummary(
        case_count=count,
        retrieval_hit_rate=sum(result.retrieval_hit for result in results) / count,
        groundedness_rate=sum(result.groundedness for result in results) / count,
        tool_call_accuracy=sum(result.tool_accuracy for result in results) / count,
        task_success_rate=sum(result.task_success for result in results) / count,
        latency_median_ms=median(latencies),
        latency_p95_ms=percentile(latencies, 0.95),
        estimated_cost_usd=sum(result.estimated_cost_usd for result in results),
        approval_override_rate=(numerator / denominator) if denominator else None,
        approval_override_numerator=numerator,
        approval_override_denominator=denominator,
        human_decisions_simulated=True,
    )


def run_evaluation(golden_set: Path, mode: str = "offline") -> tuple[tuple[CaseResult, ...], EvaluationSummary]:
    if mode not in ("offline", "live"):
        raise ValueError("Evaluation mode must be 'offline' or 'live'")
    cases = load_golden_set(golden_set)
    settings = Settings()

    if mode == "live":
        create_live_services(settings)

    with postgres_workflow_checkpointer(settings.database_url) as checkpointer:
        results = tuple(evaluate_case(case, checkpointer, mode, settings) for case in cases)
    return results, summarize(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run golden-set evaluation")
    parser.add_argument("--golden-set", type=Path, required=True)
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()

    try:
        results, summary = run_evaluation(args.golden_set, mode=args.mode)
    except LiveEvaluationError as exc:
        parser.error(str(exc))
    except Exception as exc:
        if args.mode == "live":
            parser.error(f"Live evaluation failed: {type(exc).__name__}: {exc}")
        raise

    settings = Settings()
    if args.mode == "offline":
        provider_names = ("deterministic-fake",)
        model_names = ("deterministic-eval",)
        cost_assumptions = "Offline: $0.00; fake providers use no paid API."
    else:
        provider_names = (settings.primary_model_provider, settings.fallback_model_provider)
        if settings.primary_model_provider == "anthropic":
            primary_model = settings.anthropic_model
        elif settings.primary_model_provider == "gemini":
            primary_model = settings.gemini_model
        else:
            primary_model = settings.groq_model
        fallback_model = settings.gemini_model if settings.fallback_model_provider == "gemini" else settings.groq_model
        model_names = (primary_model, fallback_model)
        cost_assumptions = (
            f"Live: assumed ${settings.evaluation_cost_per_1k_input_tokens_usd:.6f}/1K input tokens "
            f"and ${settings.evaluation_cost_per_1k_output_tokens_usd:.6f}/1K output tokens; "
            "configure provider pricing for exact cost. Human decisions are simulated."
        )

    json_path, markdown_path = write_evaluation_reports(
        args.reports_dir,
        args.mode,
        tuple(dict.fromkeys(model_names)),
        tuple(dict.fromkeys(provider_names)),
        cost_assumptions,
        results,
        summary,
    )

    payload = {
        "mode": args.mode,
        "provider_names": list(provider_names),
        "model_names": list(dict.fromkeys(model_names)),
        "cost_assumptions": cost_assumptions,
        "human_decisions_simulated": summary.human_decisions_simulated,
        "summary": summary.model_dump(by_alias=True),
        "cases": [result.model_dump(by_alias=True) for result in results],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(summary.model_dump_json(by_alias=True, indent=2))

    print(f"Wrote {json_path}")
    print(f"Wrote {markdown_path}")


if __name__ == "__main__":
    main()
