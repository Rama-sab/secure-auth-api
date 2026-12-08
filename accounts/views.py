"""
Views = thin HTTP layer. Each view only does: pick a serializer, call it, return a response.
All validation is in serializers.py, all role checks in permissions.py.

Default rules (from settings.py) apply unless a view overrides them:
- authentication: JWT (Authorization: Bearer <access token>)
- permission:     IsAuthenticated
"""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import api_docs
from .permissions import IsAdmin, IsSpecialist
from .serializers import (
    LoginSerializer,
    LogoutSerializer,
    RegisterSerializer,
    SafeTokenRefreshSerializer,
    UserSerializer,
)


class RegisterView(APIView):
    """POST /api/auth/register/ : an Admin creates a new Specialist account."""

    permission_classes = [IsAuthenticated, IsAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(**api_docs.REGISTER)
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)   # invalid -> 400 (handled by our exception handler)
        user = serializer.save()                     # calls RegisterSerializer.create()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema_view(post=extend_schema(**api_docs.LOGIN))
class LoginView(TokenObtainPairView):
    """POST /api/auth/login/ : email + password -> access token + refresh token.

    TokenObtainPairView already sets permission_classes = () and authentication_classes = (),
    so anyone can call it (you can't be logged in before logging in!).
    """

    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


@extend_schema_view(post=extend_schema(**api_docs.REFRESH))
class RefreshView(TokenRefreshView):
    """POST /api/auth/token/refresh/ : old refresh token -> new access + NEW refresh token.
    The old refresh token is blacklisted (ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION)."""

    serializer_class = SafeTokenRefreshSerializer


class LogoutView(APIView):
    """POST /api/auth/logout/ : blacklist the given refresh token (needs a valid access token)."""

    @extend_schema(**api_docs.LOGOUT)
    def post(self, request):
        serializer = LogoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()   # -> token.blacklist()
        return Response({"message": "Logged out successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    """GET /api/auth/me/ : who am I? Handy for a frontend after login."""

    @extend_schema(**api_docs.ME)
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AdminPingView(APIView):
    """GET /api/admin/ping/ : sample endpoint only an Admin can reach."""

    permission_classes = [IsAuthenticated, IsAdmin]

    @extend_schema(**api_docs.ADMIN_PING)
    def get(self, request):
        return Response({"message": f"pong: hello Admin {request.user.email}"})


class SpecialistPingView(APIView):
    """GET /api/specialist/ping/ : sample endpoint only a Specialist can reach."""

    permission_classes = [IsAuthenticated, IsSpecialist]

    @extend_schema(**api_docs.SPECIALIST_PING)
    def get(self, request):
        return Response({"message": f"pong: hello Specialist {request.user.email}"})


class HealthView(APIView):
    """GET /api/health/ : public check that the server is running."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(**api_docs.HEALTH)
    def get(self, request):
        return Response({"status": "ok"})
