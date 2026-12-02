from django.core.exceptions import PermissionDenied

from core.models import WorkspaceMember


def workspace_membership(user, slug=None):
    memberships = WorkspaceMember.objects.filter(user=user).select_related("workspace")
    if slug:
        memberships = memberships.filter(workspace__slug=slug)
    member = memberships.order_by("workspace__slug").first()
    if member is None:
        raise PermissionDenied("Your account does not belong to this workspace.")
    return member


def require_reviewer(member):
    if member.role != WorkspaceMember.Role.REVIEWER:
        raise PermissionDenied("A workspace reviewer must decide this approval.")
