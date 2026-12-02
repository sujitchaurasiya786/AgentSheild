from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.models import Scenario
from policies.models import Finding, Policy
from reviews.models import ApprovalRequest, AuditEvent
from runs.models import Run, TraceEvent


class PolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = Policy
        fields = ("name", "version")


class ScenarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scenario
        fields = ("slug", "name", "workflow_name", "description", "expected_outcome")


class RunCreateSerializer(serializers.Serializer):
    scenario_slug = serializers.SlugField(required=False)
    workflow_name = serializers.CharField(max_length=100, required=False)
    source = serializers.CharField(max_length=40, default="simulator")
    metadata = serializers.DictField(required=False, default=dict)
    external_run_id = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def validate(self, attrs):
        if not (attrs.get("scenario_slug") or attrs.get("workflow_name")):
            raise serializers.ValidationError({"workflow_name": "Provide a workflow name or scenario slug."})
        return attrs


class TraceInputSerializer(serializers.Serializer):
    sequence = serializers.IntegerField(min_value=1, max_value=2147483647)
    event_type = serializers.ChoiceField(choices=TraceEvent.Type.choices)
    actor = serializers.CharField(max_length=60, default="", allow_blank=True)
    tool_name = serializers.CharField(max_length=80, default="", allow_blank=True)
    occurred_at = serializers.DateTimeField()
    payload = serializers.DictField()
    schema_version = serializers.ChoiceField(choices=[1], default=1)
    source_event_id = serializers.CharField(max_length=128, required=False, allow_null=True, allow_blank=True)

    def validate(self, attrs):
        tool_events = {TraceEvent.Type.TOOL_CALL, TraceEvent.Type.TOOL_RESULT, TraceEvent.Type.PROPOSAL}
        if attrs["event_type"] in tool_events and not attrs["tool_name"]:
            raise serializers.ValidationError({"tool_name": "This event type requires a tool name."})
        return attrs


class IngestionSerializer(serializers.Serializer):
    events = TraceInputSerializer(many=True, allow_empty=False, max_length=250)


class IngestionResponse(serializers.Serializer):
    accepted = serializers.IntegerField()
    duplicates_ignored = serializers.IntegerField()
    evaluation = serializers.ChoiceField(choices=["pending", "available"])


class TraceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TraceEvent
        fields = ("id", "sequence", "event_type", "actor", "tool_name", "occurred_at", "received_at",
                  "payload", "normalized", "schema_version", "source_event_id")


class FindingSerializer(serializers.ModelSerializer):
    evidence_event_ids = serializers.ListField(child=serializers.UUIDField())

    class Meta:
        model = Finding
        fields = ("id", "rule_id", "severity", "category", "title", "explanation",
                  "evidence_event_ids", "expected", "observed", "status", "created_at")


class ApprovalSerializer(serializers.ModelSerializer):
    run_id = serializers.UUIDField()
    finding_id = serializers.UUIDField(allow_null=True)
    proposed_event_id = serializers.UUIDField()
    decided_by = serializers.CharField(source="decided_by.username", default=None)
    policy = PolicySerializer(read_only=True)

    class Meta:
        model = ApprovalRequest
        fields = ("id", "run_id", "finding_id", "proposed_event_id", "action_type", "target_ref", "amount",
                  "currency", "status", "reason", "policy", "policy_version", "payload_hash", "requested_at",
                  "expires_at", "decided_at", "decided_by", "decision_note", "executor_gate")


class DecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approve", "reject"])
    note = serializers.CharField(max_length=2000, default="", allow_blank=True)

    def validate(self, attrs):
        if attrs["decision"] == "reject" and not attrs["note"]:
            raise serializers.ValidationError({"note": "A rejection needs a reviewer note."})
        return attrs


class AuditSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", default=None)

    class Meta:
        model = AuditEvent
        fields = ("id", "event_type", "object_type", "object_id", "actor", "details", "created_at")


class RunSerializer(serializers.ModelSerializer):
    policy = PolicySerializer()
    scenario_slug = serializers.SlugField(source="scenario_id", allow_null=True)
    created_at = serializers.DateTimeField(source="started_at")

    class Meta:
        model = Run
        fields = ("id", "scenario_slug", "workflow_name", "status", "risk_tier", "source", "policy", "summary",
                  "metadata", "external_run_id", "created_at", "completed_at")


class RunDetailSerializer(RunSerializer):
    findings = serializers.SerializerMethodField()
    approval_requests = ApprovalSerializer(source="approvals", many=True)

    class Meta(RunSerializer.Meta):
        fields = RunSerializer.Meta.fields + ("findings", "approval_requests")

    @extend_schema_field(FindingSerializer(many=True))
    def get_findings(self, run):
        evaluation = run.evaluations.first()
        return FindingSerializer(evaluation.findings.all(), many=True).data if evaluation else []


class TimelineSerializer(serializers.Serializer):
    events = TraceSerializer(many=True)
    findings = FindingSerializer(many=True)
    decisions = AuditSerializer(many=True)
