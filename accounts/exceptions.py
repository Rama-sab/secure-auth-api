"""
One error format for the whole API.

Every error response looks like this:

    {
      "error": {
        "code": "validation_error",          # short, stable, machine-readable
        "message": "Some fields are invalid.",  # human-readable
        "fields": {"email": ["Enter a valid email address."]}   # only for 400 validation errors
      }
    }

DRF calls `custom_exception_handler` for every exception raised inside a view
(we registered it in settings.REST_FRAMEWORK["EXCEPTION_HANDLER"]).
"""

import logging

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

# Fallback codes for errors that do not carry their own code (for example Django's Http404).
CODE_FOR_STATUS = {
    400: "bad_request",
    401: "not_authenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    415: "unsupported_media_type",
    429: "throttled",
}


def error_body(code, message, fields=None):
    return {"error": {"code": code, "message": message, "fields": fields or {}}}


def custom_exception_handler(exc, context):
    # 1. Let DRF do its normal work first (status code, headers like WWW-Authenticate).
    response = drf_exception_handler(exc, context)

    # 2. DRF returns None for errors it does not know (bugs, database errors...).
    #    We log the full details on the server, and send the client a generic message.
    #    No stack trace, no SQL, nothing internal ever leaves the server.
    if response is None:
        logger.exception("Unhandled error in %s", context.get("view").__class__.__name__)
        return Response(
            error_body("server_error", "Something went wrong on our side. Please try again later."),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # 3. Validation errors (400): keep DRF's field-by-field messages under "fields".
    if isinstance(exc, ValidationError):
        fields = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        response.data = error_body("validation_error", "Some fields are invalid.", fields)
        return response

    # 4. Every other error (401, 403, 404, 405, 429...): DRF gives {"detail": "..."}.
    data = response.data if isinstance(response.data, dict) else {}
    message = str(data.get("detail", "Request failed."))
    code = getattr(exc, "default_code", None) or CODE_FOR_STATUS.get(response.status_code, "error")
    response.data = error_body(code, message)
    return response
