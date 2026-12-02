import django_filters

from runs.models import RiskTier, Run


class RunFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(choices=Run.Status.choices)
    risk = django_filters.ChoiceFilter(field_name="risk_tier", choices=RiskTier.choices)
    scenario = django_filters.CharFilter(field_name="scenario__slug")
    started_after = django_filters.IsoDateTimeFilter(field_name="started_at", lookup_expr="gte")
    started_before = django_filters.IsoDateTimeFilter(field_name="started_at", lookup_expr="lte")

    class Meta:
        model = Run
        fields = ["status", "risk", "scenario", "started_after", "started_before"]
