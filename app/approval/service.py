from app.approval.models import ApprovalDecision, ApprovalRequest
from app.graph.state import ApprovalStatus, RequestGraphState, WorkflowStatus


def resolve_approval(state: RequestGraphState, decision: ApprovalRequest, action: ApprovalDecision) -> RequestGraphState:
    if action == ApprovalDecision.APPROVE:
        return state.model_copy(update={
            "approval_status": ApprovalStatus.APPROVED,
            "approval_subject": decision.subject,
            "approval_comment": decision.comment,
            "status": WorkflowStatus.RUNNING,
        })
    return state.model_copy(update={
        "approval_status": ApprovalStatus.REJECTED,
        "approval_subject": decision.subject,
        "approval_comment": decision.comment,
        "status": WorkflowStatus.REJECTED,
        "completed_at": state.completed_at,
    })


def allow_side_effect(state: RequestGraphState) -> bool:
    if state.interpretation is not None and state.interpretation.requires_approval:
        return state.approval_status == ApprovalStatus.APPROVED
    return state.approval_status != ApprovalStatus.REJECTED
