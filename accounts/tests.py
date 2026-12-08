"""
Automated tests for every flow and error case.

Run them with:   python manage.py test
Each test gets a fresh, empty test database, so tests never touch your real db.sqlite3.
"""

from unittest.mock import patch

import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from .models import User

ADMIN_PASSWORD = "Admin-Strong-Pass-2026"
SPEC_PASSWORD = "Spec-Strong-Pass-2026"


class BaseAPITest(APITestCase):
    """Creates one Admin and one Specialist, plus small helper methods."""

    def setUp(self):
        cache.clear()  # throttling counters live in the cache: start every test from zero
        self.admin = User.objects.create_superuser("admin@example.com", ADMIN_PASSWORD)
        self.specialist = User.objects.create_user("spec@example.com", SPEC_PASSWORD, full_name="Spec One")

    def login(self, email, password):
        return self.client.post("/api/auth/login/", {"email": email, "password": password}, format="json")

    def tokens_for(self, email, password):
        response = self.login(email, password)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["access"], response.data["refresh"]

    def auth(self, access_token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")

    def assert_error_format(self, response, status_code, code):
        self.assertEqual(response.status_code, status_code, response.data)
        self.assertEqual(set(response.data.keys()), {"error"})
        self.assertEqual(set(response.data["error"].keys()), {"code", "message", "fields"})
        self.assertEqual(response.data["error"]["code"], code)


class UserModelTests(BaseAPITest):
    def test_password_is_hashed_with_default_hasher(self):
        self.assertNotEqual(self.specialist.password, SPEC_PASSWORD)
        self.assertTrue(self.specialist.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(self.specialist.check_password(SPEC_PASSWORD))

    def test_superuser_is_admin_role(self):
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.assertEqual(self.specialist.role, User.Role.SPECIALIST)

    def test_email_is_lowercased(self):
        user = User.objects.create_user("MiXeD@Example.COM", SPEC_PASSWORD)
        self.assertEqual(user.email, "mixed@example.com")


class RegisterTests(BaseAPITest):
    url = "/api/auth/register/"
    body = {"email": "new@example.com", "full_name": "New Person", "password": "Blue-Falcon-2026"}

    def test_anonymous_gets_401(self):
        response = self.client.post(self.url, self.body, format="json")
        self.assert_error_format(response, 401, "not_authenticated")

    def test_specialist_gets_403(self):
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.auth(access)
        response = self.client.post(self.url, self.body, format="json")
        self.assert_error_format(response, 403, "permission_denied")

    def test_admin_creates_specialist(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        response = self.client.post(self.url, self.body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["role"], "SPECIALIST")
        self.assertNotIn("password", response.data)
        user = User.objects.get(email="new@example.com")
        self.assertTrue(user.check_password("Blue-Falcon-2026"))
        self.assertNotEqual(user.password, "Blue-Falcon-2026")

    def test_mass_assignment_cannot_create_admin(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        evil = {**self.body, "role": "ADMIN", "is_staff": True, "is_superuser": True}
        response = self.client.post(self.url, evil, format="json")
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, User.Role.SPECIALIST)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_validation_errors_are_field_level(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        response = self.client.post(self.url, {"email": "not-an-email"}, format="json")
        self.assert_error_format(response, 400, "validation_error")
        self.assertIn("email", response.data["error"]["fields"])
        self.assertIn("password", response.data["error"]["fields"])   # "This field is required."

    def test_bad_email_and_weak_password_reported_together(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        response = self.client.post(self.url, {"email": "bad", "password": "123"}, format="json")
        self.assert_error_format(response, 400, "validation_error")
        self.assertEqual(set(response.data["error"]["fields"]), {"email", "password"})

    def test_weak_passwords_rejected(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        for weak in ["short1", "password123", "12345678901", "new@example.com"]:
            response = self.client.post(self.url, {**self.body, "password": weak}, format="json")
            self.assert_error_format(response, 400, "validation_error")
            self.assertIn("password", response.data["error"]["fields"], weak)

    def test_duplicate_email_rejected_case_insensitive(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        response = self.client.post(self.url, {**self.body, "email": "SPEC@example.com"}, format="json")
        self.assert_error_format(response, 400, "validation_error")
        self.assertIn("email", response.data["error"]["fields"])


class LoginTests(BaseAPITest):
    def test_login_returns_tokens_with_claims(self):
        access, refresh = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        payload = jwt.decode(access, settings.SIMPLE_JWT["SIGNING_KEY"], algorithms=["HS256"])
        self.assertEqual(payload["role"], "SPECIALIST")
        self.assertEqual(str(payload["user_id"]), str(self.specialist.id))
        self.assertEqual(payload["token_type"], "access")
        self.assertIn("exp", payload)
        lifetime = payload["exp"] - payload["iat"]
        self.assertLessEqual(lifetime, 15 * 60)   # short-lived access token
        self.assertTrue(refresh)

    def test_login_is_case_insensitive_on_email(self):
        self.tokens_for("SPEC@Example.com", SPEC_PASSWORD)

    def test_unknown_email_and_wrong_password_look_identical(self):
        wrong_password = self.login("spec@example.com", "Wrong-Pass-2026")
        unknown_email = self.login("nobody@example.com", "Wrong-Pass-2026")
        self.assert_error_format(wrong_password, 401, "authentication_failed")
        self.assertEqual(wrong_password.status_code, unknown_email.status_code)
        self.assertEqual(wrong_password.data, unknown_email.data)

    def test_inactive_user_rejected_with_same_error(self):
        self.specialist.is_active = False
        self.specialist.save()
        response = self.login("spec@example.com", SPEC_PASSWORD)
        self.assert_error_format(response, 401, "authentication_failed")
        self.assertEqual(response.data, self.login("nobody@example.com", "x").data)

    def test_missing_fields_400(self):
        response = self.client.post("/api/auth/login/", {"email": "spec@example.com"}, format="json")
        self.assert_error_format(response, 400, "validation_error")

    @patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"login": "3/minute", "register": "10/minute"})
    def test_login_is_throttled(self):
        for _ in range(3):
            self.login("spec@example.com", "Wrong-Pass-2026")
        response = self.login("spec@example.com", SPEC_PASSWORD)
        self.assert_error_format(response, 429, "throttled")


class RefreshAndLogoutTests(BaseAPITest):
    def test_refresh_rotates_and_blacklists_old_token(self):
        _, refresh = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertNotEqual(response.data["refresh"], refresh)
        # Re-using the old refresh token must fail (it was blacklisted by rotation).
        reuse = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assert_error_format(reuse, 401, "token_not_valid")

    def test_refreshed_access_token_keeps_role_claim(self):
        _, refresh = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        payload = jwt.decode(response.data["access"], settings.SIMPLE_JWT["SIGNING_KEY"], algorithms=["HS256"])
        self.assertEqual(payload["role"], "ADMIN")

    def test_refresh_with_garbage_401(self):
        response = self.client.post("/api/auth/token/refresh/", {"refresh": "garbage"}, format="json")
        self.assert_error_format(response, 401, "token_not_valid")

    def test_refresh_for_deleted_user_401_not_500(self):
        _, refresh = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.specialist.delete()
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assert_error_format(response, 401, "authentication_failed")

    def test_logout_blacklists_refresh_token(self):
        access, refresh = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.auth(access)
        response = self.client.post("/api/auth/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 200)
        # The refresh token is dead now.
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assert_error_format(response, 401, "token_not_valid")
        # Logging out twice with the same token is a 400.
        response = self.client.post("/api/auth/logout/", {"refresh": refresh}, format="json")
        self.assert_error_format(response, 400, "validation_error")

    def test_logout_requires_access_token(self):
        _, refresh = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        response = self.client.post("/api/auth/logout/", {"refresh": refresh}, format="json")
        self.assert_error_format(response, 401, "not_authenticated")

    def test_cannot_logout_someone_elses_token(self):
        _, admin_refresh = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        spec_access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.auth(spec_access)
        response = self.client.post("/api/auth/logout/", {"refresh": admin_refresh}, format="json")
        self.assert_error_format(response, 400, "validation_error")

    def test_access_token_cannot_be_used_as_refresh(self):
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        response = self.client.post("/api/auth/token/refresh/", {"refresh": access}, format="json")
        self.assert_error_format(response, 401, "token_not_valid")


class RolePermissionTests(BaseAPITest):
    def test_admin_ping(self):
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.auth(access)
        self.assertEqual(self.client.get("/api/admin/ping/").status_code, 200)
        self.assert_error_format(self.client.get("/api/specialist/ping/"), 403, "permission_denied")

    def test_specialist_ping(self):
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.auth(access)
        self.assertEqual(self.client.get("/api/specialist/ping/").status_code, 200)
        self.assert_error_format(self.client.get("/api/admin/ping/"), 403, "permission_denied")

    def test_no_token_401_and_bad_token_401(self):
        self.assert_error_format(self.client.get("/api/admin/ping/"), 401, "not_authenticated")
        self.auth("not.a.real.token")
        self.assert_error_format(self.client.get("/api/admin/ping/"), 401, "token_not_valid")

    def test_forged_role_claim_is_rejected(self):
        """A specialist edits their token to say ADMIN. The signature no longer matches."""
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        payload = jwt.decode(access, options={"verify_signature": False})
        payload["role"] = "ADMIN"
        forged = jwt.encode(payload, "attacker-does-not-know-the-real-signing-key", algorithm="HS256")
        self.auth(forged)
        self.assert_error_format(self.client.get("/api/admin/ping/"), 401, "token_not_valid")

    def test_role_is_read_from_database_not_token(self):
        """Admin is demoted after login: the old token still says ADMIN, but access is denied."""
        access, _ = self.tokens_for("admin@example.com", ADMIN_PASSWORD)
        self.admin.role = User.Role.SPECIALIST
        self.admin.save()
        self.auth(access)
        self.assert_error_format(self.client.get("/api/admin/ping/"), 403, "permission_denied")

    def test_deactivated_user_token_stops_working(self):
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.specialist.is_active = False
        self.specialist.save()
        self.auth(access)
        self.assert_error_format(self.client.get("/api/specialist/ping/"), 401, "authentication_failed")

    def test_me_endpoint(self):
        access, _ = self.tokens_for("spec@example.com", SPEC_PASSWORD)
        self.auth(access)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "spec@example.com")
        self.assertNotIn("password", response.data)


class ErrorHandlingTests(BaseAPITest):
    def test_wrong_method_uses_error_format(self):
        response = self.client.get("/api/auth/login/")
        self.assert_error_format(response, 405, "method_not_allowed")

    def test_malformed_json_uses_error_format(self):
        response = self.client.post("/api/auth/login/", data="{bad json", content_type="application/json")
        self.assert_error_format(response, 400, "parse_error")

    def test_health_is_public(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)
