# Study Guide: Understand Every Line Before the 1:1

Read the files in this order. Each one is short and commented.

1. `config/settings.py`: the "control panel" (DRF defaults, JWT settings, throttles, CORS, env variables)
2. `accounts/models.py`: what a user *is*
3. `accounts/serializers.py`: what input is accepted, and how tokens get the `role` claim
4. `accounts/permissions.py`: who may do what
5. `accounts/views.py` + `accounts/urls.py` + `config/urls.py`: how URLs reach code
6. `accounts/exceptions.py`: how every error gets the same shape
7. `accounts/tests.py`: proof that everything above works (read the test names, they act as a specification)

---

## How one request travels through the code

Example: `GET /api/admin/ping/` with `Authorization: Bearer eyJ...`

```
1. Middleware        SecurityMiddleware, CorsMiddleware (adds CORS headers if the Origin is allowed) ...
2. URL routing       config/urls.py  "api/"  ->  accounts/urls.py  "admin/ping/"  ->  AdminPingView
3. Authentication    JWTAuthentication: reads the header, checks signature + exp + type,
                     loads the User from the DB by user_id, checks is_active  ->  request.user
                     (bad token -> 401 token_not_valid, raised right here)
4. Permissions       IsAuthenticated (no user -> 401), then IsAdmin (user.role != ADMIN -> 403)
5. Throttling        only on views that set throttle_scope (login, register)
6. The view method   get() returns Response({"message": "pong..."})
7. If anything raised an exception in 3 to 6, custom_exception_handler builds {"error": {...}}
```

Example: `POST /api/auth/login/` → `LoginView` (no authentication or permission needed) → throttle "login" →
`LoginSerializer.validate()` → Django `authenticate()` → checks password hash → `get_token()` adds `role` →
returns `{"access", "refresh"}`.

---

## The 5 lab topics: key ideas and where to point in the code

### 1. Django and DRF foundations
- **Project vs app:** `config/` is the project (settings, root URLs). `accounts/` is an app (one feature area).
- **DRF pieces:** `APIView` (a class with get/post methods), `Serializer` (validation + conversion),
  `permission_classes`, `throttle_classes`, `Response`.
- **Global defaults** are in `REST_FRAMEWORK` in settings. A view overrides them by setting its own attribute.

### 2. Custom user model and password hashing
- `AbstractBaseUser` gives password handling. `PermissionsMixin` gives superuser, groups and permissions.
- `USERNAME_FIELD = "email"` means we log in with email.
- `set_password()` → PBKDF2-SHA256 hash, stored as `pbkdf2_sha256$<iterations>$<salt>$<hash>`.
  `check_password()` hashes the attempt with the same salt and compares the results. A hash can't be reversed.
- `AUTH_USER_MODEL` must be set **before the first migrate** (see REPORT §2).

### 3. JWT and SimpleJWT basics
- A JWT is `header.payload.signature`, each part base64url-encoded. The payload is **readable by anyone**.
  The signature (HMAC-SHA256 with `JWT_SIGNING_KEY`) makes it **tamper-proof**.
- **Access token** = short-lived, sent with every request. **Refresh token** = longer-lived, used only to get new tokens.
- Custom claim: `LoginSerializer.get_token()` adds `token["role"]`. The access token copies it from the refresh token.

### 4. Authorization, logout, token lifecycle
- Lifecycle: **login** → access (10 min) + refresh (1 day) → **refresh** → new pair, old refresh blacklisted →
  **logout** → current refresh blacklisted → the access token dies at its `exp`.
- 401 = "who are you?" (no or invalid token). 403 = "I know who you are, but you're not allowed".
- Roles are checked against the **database**, not the token claim (test: `test_role_is_read_from_database_not_token`).

### 5. Validation, errors, security threats
- All validation is in serializers. Views call `is_valid(raise_exception=True)`.
- One error format through `EXCEPTION_HANDLER`. Unknown errors → generic 500, details only in server logs.
- Threats and defenses: see the table in REPORT §7.

---

## Questions you may be asked (with short answers)

1. **Why a custom user model before the first migration?** Other tables point to the user table. Changing it later means rewriting those links by hand.
2. **Where is the password hashed?** `UserManager.create_user` → `user.set_password()`. Default hasher: PBKDF2-SHA256.
3. **How do you guarantee the password never leaves the server?** `write_only=True` on input. `UserSerializer` doesn't list it. Nothing logs request bodies.
4. **What stops a client from registering as ADMIN?** The serializer only declares email, full_name and password. Unknown keys are dropped. `create()` forces SPECIALIST. There is a test for it.
5. **Why is register Admin-only?** Specialists are staff accounts, so an Admin should decide who gets one. It also prevents mass sign-ups and email probing.
6. **What's inside your access token?** token_type, exp, iat, jti, user_id, role.
7. **If anyone can read the token, why is it safe?** It's signed. Changing `role` breaks the signature → 401 (test: `test_forged_role_claim_is_rejected`). And roles are checked against the database anyway.
8. **Why 10 minutes and 1 day?** A short access token limits the damage from theft. The refresh token keeps the user logged in for a working day.
9. **What does rotation give you?** Each refresh token is single-use. A replayed old one gets 401.
10. **Why can't you log out a JWT?** The server keeps no state for it. It's valid until `exp`. We store a blacklist for refresh tokens. Access tokens live at most 10 more minutes.
11. **Why does logout require an access token?** Only the logged-in owner can log out. We also check that the refresh token's `user_id` matches.
12. **Why the same error for unknown email and wrong password?** So attackers can't find out which emails exist (user enumeration). Django even runs the hasher for unknown users to make the timing similar.
13. **What happens to an inactive user?** Login: the same generic 401. Existing tokens: rejected by `CHECK_USER_IS_ACTIVE`.
14. **401 vs 403?** 401 = not authenticated (missing or invalid token). 403 = authenticated, wrong role.
15. **How does throttling work?** `ScopedRateThrottle` counts requests per IP (or per user) per scope in the cache. Over the limit → 429.
16. **Why CORS, and why not allow all?** Browsers block cross-origin calls unless the server allows them. We list only our frontend origins.
17. **Where are the secrets?** In `.env` (git-ignored), loaded by python-dotenv into environment variables, and read in settings.
18. **What if a bug raises an exception?** `custom_exception_handler` logs it and returns a generic 500 JSON, with no stack trace.
19. **Why a separate JWT signing key?** You can rotate it (which logs everyone out) without touching Django's SECRET_KEY, and the reverse.
20. **What would you improve for production?** See REPORT §9: Redis throttling, HTTPS, PostgreSQL, refresh-reuse detection, password reset.

---

## Hands-on exercises (good practice for VibeLearn's tasks)

1. In `.env`, set `JWT_ACCESS_MINUTES=1`, restart the server, log in, wait 70 seconds, and call `/api/admin/ping/`.
   You should get `token_not_valid` ("Token is expired"). Then use refresh to continue.
2. Paste an access token into <https://jwt.io> and find `role`, `user_id` and `exp`.
3. Add a `phone` field to `User`: edit `models.py`, run `python manage.py makemigrations` then `migrate`, and add the field to `UserSerializer`.
4. Write an `IsAdminOrSpecialist` permission (hint: both roles in a list), and use it on `/api/auth/me/`.
5. Change `THROTTLE_LOGIN_RATE` to `2/minute` and watch the 429 come sooner.
6. Break something on purpose: in `permissions.py`, change `IsSpecialist.required_role` to `User.Role.ADMIN`,
   run `python manage.py test`, and read which tests fail and why. Then undo the change.
