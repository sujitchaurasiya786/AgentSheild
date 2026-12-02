from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.access import require_reviewer, workspace_membership
from core.errors import WorkflowError
from policies.evaluator import RULES
from policies.models import Finding
from reviews.models import ApprovalRequest, AuditEvent
from reviews.services import review_decision
from runs.evaluation import evaluate_run, replay_scenario
from runs.filters import RunFilter
from runs.models import RiskTier, Run


def get_member(request):
    return workspace_membership(request.user)


def page(request, template, member, section, **context):
    return render(request, f"web/{template}.html", {
        "workspace": member.workspace, "member": member, "section": section, **context,
    })


@login_required
def overview(request):
    member = get_member(request)
    runs = member.workspace.runs.select_related("scenario", "policy")
    counts = runs.aggregate(
        total=Count("id"),
        flagged=Count("id", filter=Q(risk_tier__in=[RiskTier.HIGH, RiskTier.CRITICAL])),
        completed=Count("id", filter=Q(status=Run.Status.COMPLETED)),
    )
    counts["pending"] = ApprovalRequest.objects.filter(
        run__workspace=member.workspace, status=ApprovalRequest.Status.PENDING, expires_at__gt=timezone.now()
    ).count()
    filters = RunFilter(request.GET, queryset=runs)
    return page(request, "overview", member, "overview", counts=counts, filters=filters,
                runs=Paginator(filters.qs, 12).get_page(request.GET.get("page")))


@login_required
def scenario_lab(request):
    member = get_member(request)
    return page(request, "scenarios", member, "scenarios",
                scenarios=member.workspace.scenarios.filter(enabled=True))


@login_required
@require_POST
def replay(request, slug):
    member = get_member(request)
    scenario = get_object_or_404(member.workspace.scenarios, slug=slug, enabled=True)
    try:
        run, _ = replay_scenario(member.workspace, scenario, uuid4().hex)
    except WorkflowError as exc:
        messages.error(request, str(exc.detail))
        return redirect("web:scenarios")
    return redirect("web:run", run_id=run.pk)


@login_required
def run_detail(request, run_id):
    member = get_member(request)
    run = get_object_or_404(member.workspace.runs.select_related("policy", "scenario"), pk=run_id)
    events = list(run.events.all())
    by_id = {str(event.pk): event for event in events}
    evaluation = run.evaluations.first()
    findings = list(evaluation.findings.all()) if evaluation else []
    for finding in findings:
        finding.evidence = [by_id[event_id] for event_id in finding.evidence_event_ids if event_id in by_id]
    return page(
        request, "run", member, "overview", run=run, events=events, findings=findings, evaluation=evaluation,
        approvals=run.approvals.select_related("decided_by"), audit_events=run.audit_events.select_related("actor"),
    )


@login_required
@require_POST
def evaluate(request, run_id):
    member = get_member(request)
    run = get_object_or_404(member.workspace.runs, pk=run_id)
    try:
        evaluate_run(run)
    except WorkflowError as exc:
        messages.error(request, str(exc.detail))
    else:
        messages.success(request, "Evaluation is up to date.")
    return redirect("web:run", run_id=run.pk)


@login_required
@require_POST
@transaction.atomic
def acknowledge(request, run_id, finding_id):
    member = get_member(request)
    run = get_object_or_404(member.workspace.runs.select_for_update(), pk=run_id)
    finding = get_object_or_404(run.findings, pk=finding_id)
    if finding.status == Finding.Status.OPEN:
        finding.status = Finding.Status.ACKNOWLEDGED
        finding.save(update_fields=["status"])
        AuditEvent.objects.create(
            workspace=member.workspace, actor=member.user, run=run, event_type="finding_acknowledged",
            object_type="finding", object_id=finding.pk, details={"rule_id": finding.rule_id},
        )
        messages.success(request, "Finding acknowledged.")
    return redirect("web:run", run_id=run.pk)


@login_required
def approval_queue(request):
    member = get_member(request)
    approvals = ApprovalRequest.objects.filter(run__workspace=member.workspace).select_related(
        "run", "run__scenario", "finding", "decided_by",
    )
    status = request.GET.get("status", "pending")
    if status == ApprovalRequest.Status.PENDING:
        approvals = approvals.filter(status=status, expires_at__gt=timezone.now())
    elif status == ApprovalRequest.Status.EXPIRED:
        approvals = approvals.filter(Q(status=status) | Q(status="pending", expires_at__lte=timezone.now()))
    elif status in ApprovalRequest.Status.values:
        approvals = approvals.filter(status=status)
    elif status != "all":
        raise Http404("Unknown approval state.")
    return page(request, "approvals", member, "approvals", status=status, now=timezone.now(),
                approvals=Paginator(approvals, 12).get_page(request.GET.get("page")))


@login_required
@require_POST
def decide(request, approval_id):
    member = get_member(request)
    require_reviewer(member)
    approval = get_object_or_404(ApprovalRequest, pk=approval_id, run__workspace=member.workspace)
    try:
        review_decision(member, approval, request.POST.get("decision", ""), request.POST.get("note", ""))
    except WorkflowError as exc:
        messages.error(request, str(exc.detail))
        return redirect("web:approvals")
    messages.success(request, "Reviewer decision recorded in the audit trail.")
    return redirect("web:run", run_id=approval.run_id)


@login_required
def policies(request):
    member = get_member(request)
    policy = member.workspace.policies.filter(active=True).order_by("-version", "-created_at").first()
    rule_list = [(rule_id, title) for rule_id, (_, title) in RULES.items()]
    return page(request, "policy", member, "policy", policy=policy, rules=rule_list)
