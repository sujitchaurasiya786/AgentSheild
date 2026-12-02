from dataclasses import asdict
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from policies.evaluator import VERSION, evaluate
from policies.models import Evaluation, Finding
from reviews.models import ApprovalRequest
from reviews.services import action_digest, audit, current_trace, expire, expire_pending, was_simulated
from runs.ingestion import active_policy, append_events, create_run, digest
from runs.models import Run


def create_approval(run, policy, result, events, findings):
    action = result.action
    proposed_event = next(event for event in events if str(event.pk) == action.event_id)
    payload_hash = action_digest(action, proposed_event)
    matching = [finding for finding in findings if action.event_id in finding.evidence_event_ids]
    finding = max(matching, key=lambda item: {"medium": 1, "high": 2, "critical": 3}[item.severity], default=None)
    ttl = policy.rules.get("approval_ttl_minutes", 60)
    if type(ttl) is not int or not 1 <= ttl <= 1440:
        ttl = 60
    approval = ApprovalRequest.objects.create(
        run=run, finding=finding, policy=policy, policy_version=policy.version, proposed_event=proposed_event,
        action_type="issue_refund", target_ref=action.target_ref, amount=action.amount, currency=action.currency,
        payload_hash=payload_hash, reason=finding.explanation if finding else result.summary,
        expires_at=timezone.now() + timedelta(minutes=ttl),
    )
    audit(run, approval, "approval_requested", payload_hash=payload_hash, policy_version=policy.version)


@transaction.atomic
def evaluate_run(run):
    run = Run.objects.select_for_update().get(pk=run.pk)
    policy = active_policy(run.workspace_id)
    events, values = current_trace(run)
    fingerprint = digest({
        "events": [event.content_digest for event in events], "rules": policy.rules,
        "policy": str(policy.pk), "evaluator": VERSION,
    })
    previous = run.evaluations.first()
    if previous and previous.input_digest == fingerprint:
        for approval in run.approvals.filter(status=ApprovalRequest.Status.PENDING, expires_at__lte=timezone.now()):
            expire(approval, run, "approval_expired")
        if (
            previous.result["needs_approval"] and run.status == Run.Status.REVIEW
            and not run.approvals.filter(status=ApprovalRequest.Status.PENDING).exists()
            and not was_simulated(run, previous.result["action"]["target_ref"])
        ):
            result = evaluate(values, policy.rules)
            create_approval(run, policy, result, events, list(previous.findings.all()))
        return run

    expire_pending(run, "evaluation_changed")
    result = evaluate(values, policy.rules)
    evaluation = Evaluation.objects.create(
        run=run, policy=policy, policy_version=policy.version, evaluator_version=VERSION,
        input_digest=fingerprint, result=result.snapshot(), supersedes=previous,
    )
    findings = Finding.objects.bulk_create([
        Finding(run=run, evaluation=evaluation, **asdict(finding)) for finding in result.findings
    ])
    run.policy = policy
    run.status = result.status
    run.risk_tier = result.risk_tier
    run.summary = result.summary
    if result.needs_approval and result.action:
        if was_simulated(run, result.action.target_ref):
            run.status = Run.Status.FAILED if findings else Run.Status.COMPLETED
            run.summary = "A simulated refund has already been released for this order in this run."
        else:
            create_approval(run, policy, result, events, findings)
    run.completed_at = None if run.status == Run.Status.REVIEW else timezone.now()
    run.save(update_fields=["policy", "status", "risk_tier", "summary", "completed_at"])
    return run


@transaction.atomic
def replay_scenario(workspace, scenario, key):
    values = {"scenario_slug": scenario.slug, "workflow_name": scenario.workflow_name, "source": "simulator"}
    run, created = create_run(workspace, values, key)
    if created:
        append_events(run, scenario.seed_trace, "seed-trace")
        run = evaluate_run(run)
    return run, created
