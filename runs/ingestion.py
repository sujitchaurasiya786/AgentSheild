import hashlib
import json
import re
from datetime import timezone as utc_timezone

from django.db import transaction
from django.utils.dateparse import parse_datetime

from core.errors import WorkflowError
from policies.models import Policy
from runs.models import IngestionBatch, RiskTier, Run, TraceEvent


KEY = re.compile(r"[!-~]{1,128}\Z")


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def checked_key(value):
    if not value or not KEY.fullmatch(value):
        raise WorkflowError("Provide an Idempotency-Key of 1–128 visible ASCII characters.",
                            "idempotency_key_required", 400)
    return value


def active_policy(workspace_id):
    policy = Policy.objects.filter(workspace_id=workspace_id, active=True).order_by("-version", "-created_at").first()
    if policy is None:
        raise WorkflowError("No active refund policy is configured.", "policy_unavailable")
    return policy


@transaction.atomic
def create_run(workspace, values, key):
    key = checked_key(key)
    request_digest = digest(values)
    type(workspace).objects.select_for_update().get(pk=workspace.pk)
    previous = Run.objects.filter(workspace=workspace, idempotency_key=key).first()
    if previous:
        if previous.request_digest != request_digest:
            raise WorkflowError("This key was used for a different run request.", "idempotency_conflict")
        return previous, False

    scenario_slug = values.get("scenario_slug")
    scenario = None
    if scenario_slug:
        scenario = workspace.scenarios.filter(pk=scenario_slug, enabled=True).first()
        if scenario is None:
            raise WorkflowError("The selected scenario is not available.", "scenario_not_found", 404)
        if values.get("workflow_name") not in (None, scenario.workflow_name):
            raise WorkflowError("The workflow must match the selected scenario.", "workflow_mismatch", 400)
    run = Run.objects.create(
        workspace=workspace, scenario=scenario, policy=active_policy(workspace.pk), idempotency_key=key,
        request_digest=request_digest, workflow_name=values.get("workflow_name") or scenario.workflow_name,
        source=values["source"], metadata=values.get("metadata", {}), external_run_id=values.get("external_run_id", ""),
    )
    return run, True


def canonical_event(values):
    occurred_at = values["occurred_at"]
    if isinstance(occurred_at, str):
        occurred_at = parse_datetime(occurred_at)
    return {
        "sequence": values["sequence"],
        "event_type": values["event_type"],
        "actor": values.get("actor", ""),
        "tool_name": values.get("tool_name", ""),
        "occurred_at": occurred_at.astimezone(utc_timezone.utc).isoformat(),
        "payload": values["payload"],
        "schema_version": values.get("schema_version", 1),
        "source_event_id": values.get("source_event_id") or None,
    }


def normalize(payload):
    normalized = payload.copy()
    if isinstance(normalized.get("order_id"), str):
        normalized["order_id"] = normalized["order_id"].strip()
    if isinstance(normalized.get("currency"), str):
        normalized["currency"] = normalized["currency"].strip().upper()
    return normalized


@transaction.atomic
def append_events(run, values, key):
    from reviews.services import expire_pending

    key = checked_key(key)
    run = Run.objects.select_for_update().get(pk=run.pk)
    items = sorted(map(canonical_event, values), key=lambda item: item["sequence"])
    batch_digest = digest(items)
    previous = run.ingestion_batches.filter(key=key).first()
    if previous:
        if previous.digest != batch_digest:
            raise WorkflowError("This key was used for a different event batch.", "idempotency_conflict")
        return 0, len(items)

    existing = {event.sequence: event for event in run.events.all()}
    source_ids = {event.source_event_id for event in existing.values() if event.source_event_id}
    pending = []
    for item in items:
        item_digest = digest(item)
        sequence = item["sequence"]
        source_id = item["source_event_id"]
        if sequence in existing:
            if existing[sequence].content_digest != item_digest:
                raise WorkflowError(f"Sequence {sequence} already contains a different event.", "sequence_conflict")
        else:
            if source_id and source_id in source_ids:
                raise WorkflowError("The source event ID already belongs to a different sequence.", "source_event_conflict")
            event = TraceEvent(run=run, **item, content_digest=item_digest, normalized=normalize(item["payload"]))
            pending.append(event)
            existing[sequence] = event
            if source_id:
                source_ids.add(source_id)

    TraceEvent.objects.bulk_create(pending)
    IngestionBatch.objects.create(run=run, key=key, digest=batch_digest)
    if pending:
        expire_pending(run, "trace_changed")
        run.status = Run.Status.RECEIVED
        run.risk_tier = RiskTier.UNKNOWN
        run.summary = "New events are ready for evaluation."
        run.completed_at = None
        run.save(update_fields=["status", "risk_tier", "summary", "completed_at"])
    return len(pending), len(items) - len(pending)
