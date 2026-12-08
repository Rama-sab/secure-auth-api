"""
Django settings for the Secure Authentication API.

Read this file top to bottom: every block has a short comment saying WHY it is here.
Secrets are NEVER written in this file. They come from environment variables,
which we load from a local `.env` file (that file is ignored by git).
"""

import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from the `.env` file next to manage.py into os.environ.
load_dotenv(BASE_DIR / ".env")


def get_env(name, default=None, required=False):
    """Read one environment variable. Stop with a clear message if a required one is missing."""
    value = os.environ.get(name, default)
    if required and (not value or value.startswith("replace-me")):
        raise ImproperlyConfigured(
            f"Environment variable {name} is missing or still has its placeholder value. "
            f"Copy .env.example to .env and fill it in (see README, Step 5)."
        )
    return value


def get_list(name, default=""):
    """Turn 'a,b,c' into ['a', 'b', 'c'] (empty items are dropped)."""
    return [item.strip() for item in get_env(name, default).split(",") if item.strip()]


# --------------------------------------------------------------------------
# Core security settings (all loaded from the environment)
# --------------------------------------------------------------------------
SECRET_KEY = get_env("DJANGO_SECRET_KEY", required=True)
DEBUG = get_env("DJANGO_DEBUG", "False").lower() == "true"
ALLOWED_HOSTS = get_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")


# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",                              # Django REST Framework
    "rest_framework_simplejwt",                    # JWT tokens
    "rest_framework_simplejwt.token_blacklist",    # server-side list of revoked refresh tokens
    "corsheaders",                                 # CORS (which browser origins may call us)
    "drf_spectacular",                             # OpenAPI / Swagger documentation
    # Our app
    "accounts",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",       # must be high up, before CommonMiddleware
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# --------------------------------------------------------------------------
# Database: SQLite is a single file, perfect for a lab. No server to install.
# --------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# --------------------------------------------------------------------------
# Users and passwords
# --------------------------------------------------------------------------
# Our own user model. This line must exist BEFORE the first `migrate`,
# because every auth table and foreign key is built around it.
AUTH_USER_MODEL = "accounts.User"

# Django's password validators. They run on registration (see RegisterSerializer)
# and on `createsuperuser`.
AUTH_PASSWORD_VALIDATORS = [
    {
        # Rejects passwords too similar to the user's email or name.
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email", "full_name")},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# We do not set PASSWORD_HASHERS, so Django uses its default: PBKDF2 with SHA256.


# --------------------------------------------------------------------------
# Django REST Framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    # Every request is authenticated by reading "Authorization: Bearer <access token>".
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    # Secure by default: every endpoint needs a logged-in user unless a view says otherwise.
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    # Rate limits used by the login and register views (throttle_scope = "login" / "register").
    "DEFAULT_THROTTLE_RATES": {
        "login": get_env("THROTTLE_LOGIN_RATE", "5/minute"),
        "register": get_env("THROTTLE_REGISTER_RATE", "10/minute"),
    },
    # One error format for the whole API: {"error": {"code", "message", "fields"}}.
    "EXCEPTION_HANDLER": "accounts.exceptions.custom_exception_handler",
    # Lets drf-spectacular build the OpenAPI (Swagger) docs.
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}


# --------------------------------------------------------------------------
# SimpleJWT (JSON Web Tokens)
# --------------------------------------------------------------------------
SIMPLE_JWT = {
    # Short-lived access token: if stolen, it is useful only for a few minutes.
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(get_env("JWT_ACCESS_MINUTES", "10"))),
    # Longer refresh token: lets the user stay logged in without typing the password again.
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(get_env("JWT_REFRESH_DAYS", "1"))),
    # Every refresh gives a NEW refresh token ...
    "ROTATE_REFRESH_TOKENS": True,
    # ... and the old one goes on the blacklist, so it can't be used again.
    "BLACKLIST_AFTER_ROTATION": True,
    # HS256 = HMAC with SHA-256, signed with a secret key kept only on the server.
    "ALGORITHM": "HS256",
    # A separate key from SECRET_KEY, so each can be rotated on its own.
    "SIGNING_KEY": get_env("JWT_SIGNING_KEY", required=True),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    # Reject tokens of users who were deactivated after the token was issued.
    "CHECK_USER_IS_ACTIVE": True,
}


# --------------------------------------------------------------------------
# CORS: list exactly which frontend origins may call this API from a browser.
# We never use CORS_ALLOW_ALL_ORIGINS = True.
# --------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = get_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173"
)
# Tokens travel in the Authorization header, not cookies, so no credentials are needed.
CORS_ALLOW_CREDENTIALS = False


# --------------------------------------------------------------------------
# API documentation (Swagger UI at /api/docs/)
# --------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "Secure Authentication API",
    "DESCRIPTION": (
        "JWT authentication with two roles: ADMIN and SPECIALIST.\n\n"
        "How to try it here: call **POST /api/auth/login/**, copy the `access` value, "
        "click **Authorize** (top right) and paste it. Every error uses the format "
        '`{"error": {"code": ..., "message": ..., "fields": {...}}}`.'
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}


# --------------------------------------------------------------------------
# Logging: errors go to the terminal. We never log request bodies (they contain passwords).
# --------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    # 4xx answers (wrong password, missing token...) are normal, not server problems: don't print them.
    "loggers": {"django.request": {"level": "ERROR"}},
}


# --------------------------------------------------------------------------
# Standard Django settings
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
