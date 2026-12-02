from django.contrib.auth import views as auth
from django.urls import path

from web import views


app_name = "web"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("login/", auth.LoginView.as_view(template_name="web/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("scenarios/", views.scenario_lab, name="scenarios"),
    path("scenarios/<slug:slug>/replay/", views.replay, name="replay"),
    path("runs/<uuid:run_id>/", views.run_detail, name="run"),
    path("runs/<uuid:run_id>/evaluate/", views.evaluate, name="evaluate"),
    path("runs/<uuid:run_id>/findings/<uuid:finding_id>/acknowledge/", views.acknowledge, name="acknowledge"),
    path("approvals/", views.approval_queue, name="approvals"),
    path("approvals/<uuid:approval_id>/decision/", views.decide, name="decide"),
    path("policy/", views.policies, name="policy"),
]
