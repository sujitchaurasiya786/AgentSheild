from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class WorkflowError(APIException):
    def __init__(self, message, code="workflow_conflict", status=409):
        self.status_code = status
        super().__init__(message, code=code)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, WorkflowError):
        code, message, details = exc.detail.code, str(exc.detail), {}
    elif isinstance(exc, PermissionDenied):
        code, message, details = "permission_denied", str(exc) or "Permission denied.", {}
    elif isinstance(exc, Http404):
        code, message, details = "not_found", "The requested record was not found.", {}
    elif isinstance(response.data, dict) and set(response.data) == {"detail"}:
        detail = response.data["detail"]
        code, message, details = getattr(detail, "code", "request_error"), str(detail), {}
    else:
        code, message, details = "validation_error", "Check the submitted fields.", response.data
    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response
