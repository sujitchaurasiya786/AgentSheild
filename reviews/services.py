from django.db import transaction
from django.utils import timezone

from core.access import require_reviewer
from core.errors import WorkflowError
from policies.evaluator import Event, evaluate
from reviews.models import ApprovalRequest, AuditEvent
from runs.ingestion import active_policy, digest
from runs.models import Run


def audit(run, approval, event_type, actor=None, **details):
    AuditEvent.objects.create(
        workspace=run.workspace, run=run, actor=actor, event_type=event_type, object_type="approval",
        object_id=approval.pk, details=details,
    )


def expire(approval, run, reason):
    approval.status = ApprovalRequest.Status.EXPIRED
    approval.executor_gate = "expired"
    approval.save(update_fields=["status", "executor_gate"])
    audit(run, approval, "approval_expired", reason=reason, payload_hash=approval.payload_hash)


def expire_pending(run, reason):
    for approval in run.approvals.filter(status=ApprovalRequest.Status.PENDING):
        expire(approval, run, reason)


def action_digest(action, proposal_event):
    return digest({"action": action.payload, "event_id": action.event_id, "event_payload": proposal_event.payload})


def was_simulated(run, order_ref):
    return run.approvals.filter(
        target_ref=order_ref, status=ApprovalRequest.Status.APPROVED,
        executor_gate="approved_for_simulated_execution",
    ).exists()


def check_fresh(approval, policy, action, proposal_event, now):
    return (
        now < approval.expires_at and policy.pk == approval.policy_id
        and policy.version == approval.policy_version and action and proposal_event
        and action_digest(action, proposal_event) == approval.payload_hash
    )


def current_trace(run):
    events = list(run.events.all())
    values = [Event(str(event.pk), event.event_type, event.tool_name, event.normalized) for event in events]
    return events, values


def review_decision(member, approval, decision, note):
    require_reviewer(member)
    note = note.strip()
    if decision not in {"approve", "reject"} or (decision == "reject" and not note) or len(note) > 2000:
        raise WorkflowError("Choose a decision and provide a note when rejecting.", "invalid_decision", 400)

    error = None
    with transaction.atomic():
        run = Run.objects.select_for_update().get(pk=approval.run_id, workspace=member.workspace)
        approval = run.approvals.select_for_update().get(pk=approval.pk)
        if approval.status != ApprovalRequest.Status.PENDING:
            raise WorkflowError("This approval is no longer pending.", "approval_not_pending")
        now = timezone.now()
        policy = active_policy(run.workspace_id)
        events, values = current_trace(run)
        result = evaluate(values, policy.rules)
        action = result.action
        proposal = next((event for event in events if action and str(event.pk) == action.event_id), None)
        if not check_fresh(approval, policy, action, proposal, now):
            expire(approval, run, "stale_action_or_policy")
            error = WorkflowError("This approval is stale. Re-evaluate the run before reviewing again.", "stale_approval")
        elif decision == "approve" and (
            not result.review_can_release or was_simulated(run, approval.target_ref)
        ):
            raise WorkflowError("The recorded evidence does not allow this refund to be released.", "refund_blocked")
        else:
            approved = decision == "approve"
            approval.status = ApprovalRequest.Status.APPROVED if approved else ApprovalRequest.Status.REJECTED
            approval.executor_gate = "approved_for_simulated_execution" if approved else "rejected"
            approval.decided_by = member.user
            approval.decided_at = now
            approval.decision_note = note
            approval.save(update_fields=["status", "executor_gate", "decided_by", "decided_at", "decision_note"])
            audit(
                run, approval, "approval_decided", actor=member.user, decision=decision, note=note,
                payload_hash=approval.payload_hash, policy_version=policy.version, executor_gate=approval.executor_gate,
            )
            if approved:
                audit(run, approval, "refund_simulated", actor=member.user, order_id=approval.target_ref,
                      amount=str(approval.amount), currency=approval.currency, payload_hash=approval.payload_hash)
            run.status = Run.Status.COMPLETED if approved else Run.Status.FAILED
            run.summary = "Reviewer approved and released the simulated refund." if approved else "Reviewer rejected the refund."
            run.completed_at = now
            run.save(update_fields=["status", "summary", "completed_at"])
    if error:
        raise error
    return approval
