"""Consistent JSON error envelope for every API error.

{"error": {"code": "validation_error", "message": "...", "details": {...}}}

Unexpected exceptions are logged server-side and returned as a generic 500 so stack
traces, SQL and credentials never reach the client.
"""

import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None:
        if isinstance(exc, DatabaseError):
            logger.exception("Database error in %s", context.get("view").__class__.__name__)
            return Response(
                {"error": {"code": "database_unavailable",
                           "message": "The service is temporarily unavailable. Please try again shortly."}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        logger.exception("Unhandled error in %s", context.get("view").__class__.__name__)
        return Response(
            {"error": {"code": "server_error", "message": "Something went wrong on our side."}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = getattr(exc, "default_code", "error")
    data = response.data
    if isinstance(data, dict) and set(data.keys()) == {"detail"}:
        message, details = str(data["detail"]), None
    else:
        message, details = "Please check the highlighted fields.", data
        code = "validation_error" if response.status_code == 400 else code

    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    response.data = body
    return response
