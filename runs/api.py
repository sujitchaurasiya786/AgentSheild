from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from core.access import workspace_membership
from reviews.models import ApprovalRequest
from reviews.services import review_decision
from runs.api_serializers import (
    ApprovalSerializer, DecisionSerializer, IngestionResponse, IngestionSerializer, RunCreateSerializer,
    RunDetailSerializer, RunSerializer, ScenarioSerializer, TimelineSerializer,
)
from runs.evaluation import evaluate_run, replay_scenario
from runs.filters import RunFilter
from runs.ingestion import append_events, create_run


IDEMPOTENCY = OpenApiParameter(
    "Idempotency-Key", str, OpenApiParameter.HEADER, required=True,
    description="Reuse the same key when retrying the same operation."
)


class DemoPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "limit"
    max_page_size = 100


class ScopedView:
    def member(self):
        return workspace_membership(self.request.user, self.request.headers.get("X-Workspace"))

    def get_run(self, run_id):
        return get_object_or_404(self.member().workspace.runs.select_related("policy"), pk=run_id)


class ScenarioList(ScopedView, generics.ListAPIView):
    serializer_class = ScenarioSerializer
    pagination_class = DemoPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            from core.models import Scenario
            return Scenario.objects.none()
        return self.member().workspace.scenarios.filter(enabled=True)


class RunList(ScopedView, generics.ListCreateAPIView):
    serializer_class = RunSerializer
    pagination_class = DemoPagination
    filterset_class = RunFilter

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            from runs.models import Run
            return Run.objects.none()
        return self.member().workspace.runs.select_related("policy", "scenario")

    @extend_schema(request=RunCreateSerializer, responses={201: RunSerializer, 200: RunSerializer},
                   parameters=[IDEMPOTENCY])
    def post(self, request, *args, **kwargs):
        serializer = RunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        run, created = create_run(self.member().workspace, serializer.validated_data,
                                  request.headers.get("Idempotency-Key"))
        return Response(RunSerializer(run).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ScenarioReplay(ScopedView, generics.GenericAPIView):
    serializer_class = RunDetailSerializer

    @extend_schema(request=None, responses={201: RunDetailSerializer, 200: RunDetailSerializer},
                   parameters=[IDEMPOTENCY])
    def post(self, request, slug):
        workspace = self.member().workspace
        scenario = get_object_or_404(workspace.scenarios, pk=slug, enabled=True)
        run, created = replay_scenario(workspace, scenario, request.headers.get("Idempotency-Key"))
        return Response(self.get_serializer(run).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class RunDetail(ScopedView, generics.GenericAPIView):
    serializer_class = RunDetailSerializer

    def get(self, request, run_id):
        return Response(self.get_serializer(self.get_run(run_id)).data)


class TraceAppend(ScopedView, generics.GenericAPIView):
    serializer_class = IngestionSerializer

    @extend_schema(responses={202: IngestionResponse}, parameters=[IDEMPOTENCY])
    def post(self, request, run_id):
        run = self.get_run(run_id)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        accepted, duplicates = append_events(run, serializer.validated_data["events"],
                                             request.headers.get("Idempotency-Key"))
        evaluation = "available" if not accepted and run.evaluations.exists() else "pending"
        return Response({"accepted": accepted, "duplicates_ignored": duplicates, "evaluation": evaluation},
                        status=status.HTTP_202_ACCEPTED)


class RunEvaluate(ScopedView, generics.GenericAPIView):
    serializer_class = RunDetailSerializer

    @extend_schema(request=None)
    def post(self, request, run_id):
        run = evaluate_run(self.get_run(run_id))
        return Response(self.get_serializer(run).data)


class RunTimeline(ScopedView, generics.GenericAPIView):
    serializer_class = TimelineSerializer

    def get(self, request, run_id):
        run = self.get_run(run_id)
        evaluation = run.evaluations.first()
        return Response(self.get_serializer({
            "events": run.events.all(), "findings": evaluation.findings.all() if evaluation else [],
            "decisions": run.audit_events.select_related("actor"),
        }).data)


class ApprovalList(ScopedView, generics.ListAPIView):
    serializer_class = ApprovalSerializer
    pagination_class = DemoPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ApprovalRequest.objects.none()
        approvals = ApprovalRequest.objects.filter(run__workspace=self.member().workspace).select_related(
            "decided_by", "policy"
        )
        state = self.request.query_params.get("status", "pending")
        if state == "all":
            return approvals
        if state not in ApprovalRequest.Status.values:
            raise serializers.ValidationError({"status": "Unknown approval status."})
        approvals = approvals.filter(status=state)
        if state == ApprovalRequest.Status.PENDING:
            approvals = approvals.filter(expires_at__gt=timezone.now())
        return approvals

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=[*ApprovalRequest.Status.values, "all"])])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ApprovalDecision(ScopedView, generics.GenericAPIView):
    serializer_class = DecisionSerializer

    @extend_schema(responses={200: ApprovalSerializer})
    def post(self, request, approval_id):
        member = self.member()
        approval = get_object_or_404(ApprovalRequest, pk=approval_id, run__workspace=member.workspace)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approval = review_decision(member, approval, **serializer.validated_data)
        return Response(ApprovalSerializer(approval).data)
