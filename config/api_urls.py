from django.db import DatabaseError, connection
from django.urls import path
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from runs import api

app_name = "api"


class HealthResponse(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField()


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: HealthResponse, 503: HealthResponse})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except DatabaseError:
            return Response({"status": "unavailable", "database": "unavailable"}, status=503)
        return Response({"status": "ok", "database": "ok"})


urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("schema/", SpectacularAPIView.as_view(api_version="v1"), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="v1:schema"), name="swagger"),
    path("scenarios/", api.ScenarioList.as_view(), name="scenarios"),
    path("scenarios/<slug:slug>/replay/", api.ScenarioReplay.as_view(), name="scenario-replay"),
    path("runs/", api.RunList.as_view(), name="runs"),
    path("runs/<uuid:run_id>/", api.RunDetail.as_view(), name="run-detail"),
    path("runs/<uuid:run_id>/events/", api.TraceAppend.as_view(), name="run-events"),
    path("runs/<uuid:run_id>/evaluate/", api.RunEvaluate.as_view(), name="run-evaluate"),
    path("runs/<uuid:run_id>/timeline/", api.RunTimeline.as_view(), name="run-timeline"),
    path("approvals/", api.ApprovalList.as_view(), name="approvals"),
    path("approvals/<uuid:approval_id>/decision/", api.ApprovalDecision.as_view(), name="approval-decision"),
]
