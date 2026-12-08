# Design Report: Secure Authentication API

**Stack:** Python 3.10 to 3.14, Django 5.2 LTS, Django REST Framework 3.16+, SimpleJWT 5.5 (with the token blacklist app), drf-spectacular, django-cors-headers, SQLite.

## 1. Architecture in one paragraph

Requests go `URL → view → authentication (JWT) → permission (role) → throttle → serializer → response`.
Views are thin. **Serializers** do all input validation, **permission classes** do all role checks, and
one **custom exception handler** turns every error into `{"error": {"code", "message", "fields"}}`.
The defaults are secure: every endpoint needs a valid access token (`IsAuthenticated`) unless it opts out.
Only login, refresh and health opt out.

## 2. User model and passwords

- **Custom user model from the first migration** (`accounts.User`: unique email as the login field, `role` ADMIN/SPECIALIST,
  `is_active`, `created_at`, `updated_at`). Why first: `AUTH_USER_MODEL` is referenced by foreign keys in
  Django's auth, admin and session tables and by the token blacklist. Changing it after tables exist means rewriting
  those relations by hand. Starting custom costs nothing and lets us add fields later with normal migrations.
- **Hashing:** only `set_password()` ever touches the password. It uses Django's default hasher
  (PBKDF2-SHA256, 1,000,000 iterations in Django 5.2) with a random salt per user. Plain text is never stored, logged or returned
  (`password` is `write_only`, and `UserSerializer` does not include it).
- **Validators:** Django's four validators (similarity to email/name, minimum length 8, common-password list,
  numeric-only) run in `RegisterSerializer` and in `createsuperuser`.
- Emails are stored in lowercase, and login looks them up with `iexact`, so `Ali@x.com` and `ali@x.com` are one account.

## 3. Registration policy

`POST /api/auth/register/` is **Admin-only** (`IsAuthenticated + IsAdmin`) and always creates a **SPECIALIST**.
The first Admin comes from `python manage.py createsuperuser`, whose manager method sets `role=ADMIN`.
**Mass assignment** is blocked by whitelisting: the serializer declares only `email`, `full_name` and `password`,
so `role`, `is_staff` or `is_superuser` in the body are dropped, and `create()` hard-codes the role.
Duplicates return **400** with a field error (case-insensitive check, plus a database unique constraint for race
conditions). Because only Admins can call this endpoint, this message does not leak registered emails to the public.

## 4. Token lifetimes and rotation

| Token | Lifetime | Reasoning |
|---|---|---|
| Access | **10 min** | Sent on every request, so it is the most exposed. Short life limits the damage if it is stolen |
| Refresh | **1 day** | Sent only to `/token/refresh/`. Gives a full working day without logging in again |

Both are signed with HS256 using `JWT_SIGNING_KEY` (separate from `SECRET_KEY`, both from environment variables).
Claims: `token_type`, `user_id`, `role` (custom claim added in `LoginSerializer.get_token`), `exp`, `iat`, `jti`.
**Rotation:** `ROTATE_REFRESH_TOKENS=True` and `BLACKLIST_AFTER_ROTATION=True`. Each refresh returns a new pair and
blacklists the old refresh token's `jti`, so every refresh token works **once**. Re-using an old one returns `401 token_not_valid`.

## 5. Logout strategy

**Why a stateless JWT can't simply be "logged out":** the server checks a JWT only by its signature and `exp`.
It keeps no record of which tokens it issued, so a valid token stays valid until it expires, whatever the client does.
To revoke a token before it expires, the server must **keep some state**.
**Our approach:** `POST /api/auth/logout/` (needs a valid access token) puts the refresh token on SimpleJWT's
**blacklist** (a database table). The serializer first checks that the token is valid, not already blacklisted,
and belongs to the caller. After that, no new access tokens can be obtained with it.
**Remaining risk window:** the **access token** is not blacklisted. It keeps working until it expires,
**at most 10 minutes** after it was issued. The client must delete both tokens on logout. We accept this trade-off
because checking a blacklist on every request would cost a database lookup and remove the main benefit of JWTs.

## 6. Authorization

`IsAdmin` and `IsSpecialist` extend a small `HasRole` base class and check **`request.user.role`**. `request.user`
is loaded **from the database** on every request by `JWTAuthentication` (from `user_id`). The `role` claim inside
the token is only a hint for the frontend. So a demoted Admin loses access immediately, and a token whose payload
was edited fails its signature check. Responses: no or invalid token → **401**, valid token with the wrong role → **403**.
`CHECK_USER_IS_ACTIVE` also makes tokens of deactivated users fail with 401.

## 7. Threat model

| Threat | Mitigation in this project | What remains |
|---|---|---|
| **Brute force / credential stuffing** | Login throttled to 5 requests per minute per IP (`ScopedRateThrottle`), register 10 per minute. PBKDF2 makes each guess slow. Strong-password validators | Attackers with many IPs can spread attempts. Per-account lockout or CAPTCHA would help. LocMem cache counters are per process |
| **Token theft** (XSS, logs, a shared device) | 10-minute access tokens. Refresh rotation. Logout blacklists. Tokens travel in headers, not URLs. CORS whitelist | A stolen access token works until it expires. Storing tokens in the browser is the frontend's responsibility (memory or httpOnly cookie, not localStorage) |
| **Replay** of a captured refresh token | Rotation with a blacklist means each refresh token is single-use. Logout kills the current one | If the attacker uses it *before* the victim does, the attacker gets the new pair. Detecting reuse and revoking the whole token family would fix this |
| **Privilege escalation** | Registration whitelist (no role field). Role hard-coded to SPECIALIST. Roles read from the database, not the token. HS256 signature blocks payload edits. Register is Admin-only | Compromise of `JWT_SIGNING_KEY` would allow forged tokens, so rotate it if it leaks |
| **User enumeration** | Unknown email, wrong password and inactive account give an **identical 401** body and code. Registration is not public | **Timing:** Django's `ModelBackend` runs the hasher even for unknown emails to equalize timing, but small differences can remain |
| **Information leakage** | The exception handler returns a generic 500 and logs details on the server only. `DEBUG=False` by default. Request bodies are never logged | Error pages in `DEBUG=True` are detailed, so use that only locally |

## 8. Validation and error handling

All input passes through serializers (`is_valid(raise_exception=True)`). Validation errors become `400 validation_error`
with **field-level** messages (`fields.email`, `fields.password`, all reported together). Unknown exceptions (bugs, database
errors) become `500 server_error` with no stack trace or SQL in the response, and are logged with `logger.exception`.
Unknown URLs return a JSON 404 when `DEBUG=False`. 35 automated tests cover every endpoint and error case.

## 9. Known limitations and next steps

1. Access tokens can't be revoked before they expire. A per-user "token version" claim checked on each request would allow that.
   SimpleJWT's `CHECK_REVOKE_TOKEN` (revoke all tokens when the password changes) is another option.
2. No refresh-token reuse detection (revoking the whole family when an old token is replayed).
3. Throttle counters use the local-memory cache. Production needs a shared cache (Redis) and `NUM_PROXIES`
   behind a proxy, so the real client IP is used.
4. SQLite and `runserver` are for development. Production needs PostgreSQL, gunicorn, HTTPS, and `SECURE_*` settings (HSTS, secure cookies).
5. The blacklist tables grow over time. Schedule `python manage.py flushexpiredtokens`.
6. HS256 uses one shared secret. If other services must verify tokens, RS256 (asymmetric keys) is better.
7. No password reset, email verification, or account lockout yet.
