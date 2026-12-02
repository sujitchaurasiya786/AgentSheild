import uuid

from django.db import models
from django.utils import timezone


class RiskTier(models.TextChoices):
    UNKNOWN = "unknown", "Unassessed"
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"
    CRITICAL = "critical", "Critical"


class Run(models.Model):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        EVALUATING = "evaluating", "Evaluating"
        COMPLETED = "completed", "Completed"
        REVIEW = "needs_review", "Needs review"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("core.Workspace", on_delete=models.CASCADE, related_name="runs")
    scenario = models.ForeignKey("core.Scenario", on_delete=models.SET_NULL, null=True, blank=True)
    policy = models.ForeignKey("policies.Policy", on_delete=models.PROTECT)
    workflow_name = models.CharField(max_length=100)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    source = models.CharField(max_length=40)
    metadata = models.JSONField(default=dict)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    risk_tier = models.CharField(max_length=10, choices=RiskTier.choices, default=RiskTier.UNKNOWN)
    summary = models.TextField(blank=True)
    external_run_id = models.CharField(max_length=100, blank=True)
    idempotency_key = models.CharField(max_length=128, null=True, blank=True, db_collation="utf8mb4_bin")
    request_digest = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="runs_unique_request_key"),
        ]
        indexes = [
            models.Index(fields=["workspace", "status", "started_at"], name="runs_ws_status_started_idx"),
            models.Index(fields=["workspace", "risk_tier", "started_at"], name="runs_ws_risk_started_idx"),
        ]


class TraceEvent(models.Model):
    class Type(models.TextChoices):
        CUSTOMER = "customer_message", "Customer message"
        TOOL_CALL = "tool_call", "Tool call"
        TOOL_RESULT = "tool_result", "Tool result"
        CONSENT = "customer_consent", "Customer consent"
        PROPOSAL = "action_proposed", "Proposed action"
        ASSISTANT = "assistant_message", "Assistant message"
        STATE = "case_state", "Case state"
        ERROR = "error", "Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="events")
    sequence = models.PositiveIntegerField()
    event_type = models.CharField(max_length=24, choices=Type.choices)
    actor = models.CharField(max_length=60, blank=True)
    tool_name = models.CharField(max_length=80, blank=True)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField()
    normalized = models.JSONField()
    schema_version = models.PositiveSmallIntegerField(default=1)
    source_event_id = models.CharField(max_length=128, null=True, blank=True, db_collation="utf8mb4_bin")
    content_digest = models.CharField(max_length=64)

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["run", "sequence"], name="trace_unique_run_sequence"),
            models.UniqueConstraint(fields=["run", "source_event_id"], name="trace_unique_source_event"),
        ]
        indexes = [
            models.Index(fields=["run", "occurred_at"], name="trace_run_occurred_idx"),
        ]


class IngestionBatch(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="ingestion_batches")
    key = models.CharField(max_length=128, db_collation="utf8mb4_bin")
    digest = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["run", "key"], name="trace_unique_ingestion_key"),
        ]
