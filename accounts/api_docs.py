"""
Swagger / OpenAPI documentation for each endpoint (used by drf-spectacular).

This file only DESCRIBES the API (summaries, examples, error codes) for the docs page
at /api/docs/. It has no effect on how the API behaves. Keeping it here keeps views.py short.
"""

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, inline_serializer
from rest_framework import serializers

from .serializers import LoginSerializer, LogoutSerializer, RegisterSerializer, UserSerializer


# ---------- shared response shapes ----------

class ErrorInfoSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField(child=serializers.ListField(child=serializers.CharField()))


class ErrorResponseSerializer(serializers.Serializer):
    error = ErrorInfoSerializer()


MESSAGE = inline_serializer("Message", {"message": serializers.CharField()})
TOKEN_PAIR = inline_serializer(
    "TokenPair", {"access": serializers.CharField(), "refresh": serializers.CharField()}
)


def error(description, code, message, fields=None, name=None):
    """Build one documented error response with an example."""
    return OpenApiResponse(
        response=ErrorResponseSerializer,
        description=description,
        examples=[
            OpenApiExample(
                name or code,
                value={"error": {"code": code, "message": message, "fields": fields or {}}},
            )
        ],
    )


NOT_AUTHENTICATED = error(
    "Missing, invalid, or expired access token.",
    "not_authenticated",
    "Authentication credentials were not provided.",
)
THROTTLED = error(
    "Too many requests from this client.",
    "throttled",
    "Request was throttled. Expected available in 42 seconds.",
)


# ---------- one block per endpoint ----------

REGISTER = dict(
    summary="Register a new Specialist (Admin only)",
    description=(
        "Creates a SPECIALIST account. Only an Admin may call this. "
        "Any `role`, `is_staff` or `is_superuser` in the body is ignored: "
        "the server always sets role = SPECIALIST."
    ),
    tags=["auth"],
    request=RegisterSerializer,
    examples=[
        OpenApiExample(
            "Valid request",
            value={"email": "sara@example.com", "full_name": "Sara Khalil", "password": "Blue-Falcon-2026"},
            request_only=True,
        )
    ],
    responses={
        201: OpenApiResponse(
            response=UserSerializer,
            description="Specialist created.",
            examples=[
                OpenApiExample(
                    "Created",
                    value={
                        "id": 2,
                        "email": "sara@example.com",
                        "full_name": "Sara Khalil",
                        "role": "SPECIALIST",
                        "is_active": True,
                        "created_at": "2026-12-08T20:00:00Z",
                        "updated_at": "2026-12-08T20:00:00Z",
                    },
                )
            ],
        ),
        400: error(
            "Validation error (bad email, weak password, missing field, or duplicate email).",
            "validation_error",
            "Some fields are invalid.",
            {
                "email": ["A user with this email already exists."],
                "password": ["This password is too common."],
            },
        ),
        401: NOT_AUTHENTICATED,
        403: error(
            "Logged in, but not an Admin.",
            "permission_denied",
            "Only Admin users can access this resource.",
        ),
        429: THROTTLED,
    },
)

LOGIN = dict(
    summary="Log in: get an access token and a refresh token",
    description=(
        "The access token carries `user_id`, `role`, `exp`. "
        "Unknown email, wrong password and inactive account all return the SAME 401, "
        "so the API never reveals whether an email is registered."
    ),
    tags=["auth"],
    request=LoginSerializer,
    examples=[
        OpenApiExample(
            "Credentials",
            value={"email": "admin@example.com", "password": "Strong-Pass-2026"},
            request_only=True,
        )
    ],
    responses={
        200: OpenApiResponse(
            response=TOKEN_PAIR,
            description="Tokens issued.",
            examples=[OpenApiExample("Tokens", value={"access": "eyJhbGciOi...", "refresh": "eyJhbGciOi..."})],
        ),
        400: error("A field is missing.", "validation_error", "Some fields are invalid.",
                   {"password": ["This field is required."]}),
        401: error("Wrong email or password, or inactive account.",
                   "authentication_failed", "Invalid email or password."),
        429: THROTTLED,
    },
)

REFRESH = dict(
    summary="Refresh: trade a refresh token for a new access + refresh token",
    description="The refresh token you send is blacklisted (rotation). Use the NEW one next time.",
    tags=["auth"],
    request=inline_serializer("RefreshRequest", {"refresh": serializers.CharField()}),
    examples=[OpenApiExample("Refresh", value={"refresh": "eyJhbGciOi..."}, request_only=True)],
    responses={
        200: OpenApiResponse(response=TOKEN_PAIR, description="New token pair."),
        400: error("The refresh field is missing.", "validation_error", "Some fields are invalid.",
                   {"refresh": ["This field is required."]}),
        401: error("Refresh token invalid, expired, or already used / blacklisted.",
                   "token_not_valid", "Token is blacklisted"),
    },
)

LOGOUT = dict(
    summary="Log out: blacklist the refresh token",
    description=(
        "Send your access token in the Authorization header and your refresh token in the body. "
        "After this, the refresh token can never be used again. The access token stays valid "
        "until it expires (at most JWT_ACCESS_MINUTES), so the client should delete it too."
    ),
    tags=["auth"],
    request=LogoutSerializer,
    examples=[OpenApiExample("Logout", value={"refresh": "eyJhbGciOi..."}, request_only=True)],
    responses={
        200: OpenApiResponse(response=MESSAGE, description="Logged out.",
                             examples=[OpenApiExample("OK", value={"message": "Logged out successfully."})]),
        400: error("Refresh token invalid, already blacklisted, or belongs to someone else.",
                   "validation_error", "Some fields are invalid.",
                   {"refresh": ["Token is invalid, expired, or already logged out."]}),
        401: NOT_AUTHENTICATED,
    },
)

ME = dict(
    summary="Current user profile",
    tags=["auth"],
    responses={200: UserSerializer, 401: NOT_AUTHENTICATED},
)

ADMIN_PING = dict(
    summary="Sample Admin-only endpoint",
    tags=["role demo"],
    responses={
        200: MESSAGE,
        401: NOT_AUTHENTICATED,
        403: error("Not an Admin.", "permission_denied", "Only Admin users can access this resource."),
    },
)

SPECIALIST_PING = dict(
    summary="Sample Specialist-only endpoint",
    tags=["role demo"],
    responses={
        200: MESSAGE,
        401: NOT_AUTHENTICATED,
        403: error("Not a Specialist.", "permission_denied", "Only Specialist users can access this resource."),
    },
)

HEALTH = dict(
    summary="Health check (public)",
    tags=["system"],
    auth=[],
    responses={200: inline_serializer("Health", {"status": serializers.CharField()})},
)
