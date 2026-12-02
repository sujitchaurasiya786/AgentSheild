from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.demo import DEFAULT_POLICY, POLICY_NAME, SCENARIOS, WORKFLOW, WORKSPACE_SLUG
from core.models import Scenario, Workspace, WorkspaceMember
from policies.models import Policy


class Command(BaseCommand):
    help = "Seed the fictional AgentShield workspace, refund policy, and scenarios."

    def add_arguments(self, parser):
        parser.add_argument("--reviewer", help="Add an existing Django user as a demo workspace reviewer.")
        parser.add_argument("--create-reviewer", action="store_true", help="Prompt for a password for a new reviewer.")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["create_reviewer"] and not options["reviewer"]:
            raise CommandError("Provide --reviewer USERNAME when creating a reviewer.")
        reviewer = None
        if options["reviewer"]:
            users = get_user_model().objects
            reviewer = users.filter(username=options["reviewer"]).first()
            if reviewer is None and options["create_reviewer"]:
                reviewer = users.model(username=options["reviewer"])
                password = getpass("Reviewer password: ")
                if getpass("Confirm password: ") != password:
                    raise CommandError("The passwords did not match.")
                try:
                    reviewer.full_clean(exclude=["password"])
                    validate_password(password, reviewer)
                except ValidationError as exc:
                    raise CommandError(" ".join(exc.messages)) from exc
                reviewer.set_password(password)
                reviewer.save()
            if reviewer is None or not reviewer.is_active:
                raise CommandError("The requested reviewer must be an existing active Django user.")
        workspace, _ = Workspace.objects.get_or_create(
            slug=WORKSPACE_SLUG, defaults={"name": "Support Assurance Demo"}
        )
        Policy.objects.get_or_create(
            workspace=workspace, name=POLICY_NAME, version=1,
            defaults={"rules": DEFAULT_POLICY, "active": True},
        )
        for fixture in SCENARIOS:
            data = fixture.copy()
            slug = data.pop("slug")
            scenario, _ = Scenario.objects.get_or_create(
                slug=slug, defaults={"workspace": workspace, "workflow_name": WORKFLOW, **data}
            )
            if scenario.workspace_id != workspace.pk:
                raise CommandError("A seeded scenario slug belongs to another workspace.")
        if reviewer is not None:
            WorkspaceMember.objects.update_or_create(
                workspace=workspace, user=reviewer, defaults={"role": WorkspaceMember.Role.REVIEWER},
            )
        self.stdout.write(self.style.SUCCESS("Demo workspace, refund policy, and three scenarios are ready."))
