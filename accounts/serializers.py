"""
Serializers = ALL input validation lives here (views never validate anything themselves).

A serializer does two jobs:
1. Incoming JSON  -> checked, cleaned Python data (or field-level errors -> 400).
2. Python objects -> outgoing JSON.
"""

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """How a user looks in our responses. The password is simply not in the list."""

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "is_active", "created_at", "updated_at"]
        read_only_fields = fields


class RegisterSerializer(serializers.Serializer):
    """
    Input for POST /api/auth/register/ (only an Admin may call it).

    Mass-assignment protection: the client can ONLY send the three fields below.
    Anything else in the body ("role": "ADMIN", "is_staff": true, ...) is not a field
    of this serializer, so DRF ignores it. The role is forced to SPECIALIST in create().
    """

    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return email

    def validate_password(self, value):
        # Run Django's password validators (length, common, numeric-only, similarity).
        # We pass an unsaved user built from the raw input, so the similarity check
        # can compare the password against the email and name.
        candidate = User(
            email=self.initial_data.get("email", ""),
            full_name=self.initial_data.get("full_name", ""),
        )
        try:
            password_validation.validate_password(value, user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError(list(error.messages))
        return value

    def create(self, validated_data):
        try:
            # role is set HERE, by the server. It never comes from the request.
            return User.objects.create_user(role=User.Role.SPECIALIST, **validated_data)
        except IntegrityError:
            # Two requests with the same email at the same moment: the database's
            # unique constraint catches the second one. Report it like a normal duplicate.
            raise serializers.ValidationError({"email": ["A user with this email already exists."]})


class LoginSerializer(TokenObtainPairSerializer):
    """
    Input for POST /api/auth/login/  ->  {"email": "...", "password": "..."}

    The parent class calls Django's authenticate(). It returns None for:
    unknown email, wrong password, AND inactive accounts. In all three cases
    we raise the SAME 401 error with the SAME message, so an attacker cannot
    tell which emails are registered (no user enumeration).
    """

    default_error_messages = {"no_active_account": "Invalid email or password."}

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)   # already contains user_id, exp, iat, jti, token_type
        token["role"] = user.role         # our custom claim (copied into the access token too)
        return token


class SafeTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Input for POST /api/auth/token/refresh/  ->  {"refresh": "..."}

    Same as SimpleJWT's version (rotate + blacklist the old token), plus one fix:
    if the user was DELETED, the parent crashes with User.DoesNotExist (a 500 error).
    We turn that into a clean 401 instead.
    """

    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist:
            raise AuthenticationFailed(self.error_messages["no_active_account"], "no_active_account")


class LogoutSerializer(serializers.Serializer):
    """
    Input for POST /api/auth/logout/  ->  {"refresh": "..."}

    Checks that the refresh token is valid, not already blacklisted, and belongs
    to the user who is logging out. save() then puts it on the blacklist.
    """

    refresh = serializers.CharField()

    def validate_refresh(self, value):
        try:
            # Building a RefreshToken verifies signature, expiry, type, and the blacklist.
            token = RefreshToken(value)
        except TokenError:
            raise serializers.ValidationError("Token is invalid, expired, or already logged out.")

        current_user = self.context["request"].user
        if str(token.get("user_id")) != str(current_user.id):
            raise serializers.ValidationError("This refresh token does not belong to you.")
        return token   # validated_data["refresh"] is now a RefreshToken object

    def save(self, **kwargs):
        self.validated_data["refresh"].blacklist()


class MessageSerializer(serializers.Serializer):
    """Simple {"message": "..."} response, used by logout and the ping endpoints."""

    message = serializers.CharField()
