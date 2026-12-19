# Evaluation Report

- Mode: `offline`
- Providers: deterministic-fake
- Models: deterministic-eval
- Human decisions simulated: `yes`
- Cost assumptions: Offline: $0.00; fake providers use no paid API.

## Summary

- Cases: 36
- Retrieval hit rate: 1.000
- Groundedness: 0.917
- Tool-call accuracy: 1.000
- Task success: 1.000
- Latency median: 144.321 ms
- Latency p95: 186.621 ms
- Estimated cost: $0.000000
- Approval override rate: 0.133 (2/15)

## Per-case results

| ID | Expected | Actual | Pass | Failure reason |
| --- | --- | --- | --- | --- |
| refund-001 | approve | approve | PASS |  |
| refund-002 | approve | approve | PASS |  |
| refund-003 | approve | approve | PASS |  |
| refund-004 | approve | approve | PASS |  |
| refund-005 | approve | approve | PASS |  |
| refund-006 | approve | approve | PASS |  |
| refund-007 | approve | approve | PASS |  |
| refund-008 | approve | approve | PASS |  |
| refund-009 | approve | approve | PASS |  |
| refund-010 | approve | approve | PASS |  |
| purchase-001 | approve | approve | PASS |  |
| purchase-002 | approve | approve | PASS |  |
| purchase-003 | approve | approve | PASS |  |
| purchase-004 | approve | approve | PASS |  |
| purchase-005 | approve | approve | PASS |  |
| purchase-006 | approve | approve | PASS |  |
| purchase-007 | approve | approve | PASS |  |
| purchase-008 | approve | approve | PASS |  |
| purchase-009 | approve | approve | PASS |  |
| policy-edge-001 | approve | approve | PASS |  |
| policy-edge-002 | unable_to_decide | unable_to_decide | PASS |  |
| policy-edge-003 | unable_to_decide | unable_to_decide | PASS |  |
| policy-edge-004 | unable_to_decide | unable_to_decide | PASS |  |
| policy-edge-005 | approve | approve | PASS |  |
| tool-failure-001 | dead_letter | dead_letter | PASS |  |
| tool-failure-002 | dead_letter | dead_letter | PASS |  |
| tool-failure-003 | dead_letter | dead_letter | PASS |  |
| citation-001 | approve | approve | PASS |  |
| citation-002 | approve | approve | PASS |  |
| citation-003 | escalated | escalated | PASS |  |
| approval-001 | approve | approve | PASS |  |
| approval-002 | deny | deny | PASS |  |
| approval-003 | approve | approve | PASS |  |
| approval-004 | approve | approve | PASS |  |
| approval-005 | deny | deny | PASS |  |
| approval-006 | approve | approve | PASS |  |
