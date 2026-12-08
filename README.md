# Secure Authentication API (Django + DRF + SimpleJWT)

The authentication backend for an app with two roles, **Admin** and **Specialist**.
It covers registration, login, JWT access and refresh tokens, token rotation, logout with a
blacklist, role-protected endpoints, one consistent error format, throttling, CORS, and
secrets kept in environment variables.

| Lab topic | Where it lives |
|---|---|
| 1. Django and DRF foundations | `config/settings.py`, `config/urls.py`, `accounts/views.py` |
| 2. Custom user model and password hashing | `accounts/models.py` |
| 3. JWT and SimpleJWT basics | `SIMPLE_JWT` in `config/settings.py`, `LoginSerializer` in `accounts/serializers.py` |
| 4. Authorization, logout, token lifecycle | `accounts/permissions.py`, `LogoutSerializer`, `RefreshView` |
| 5. Validation, errors, security threats | `accounts/serializers.py`, `accounts/exceptions.py`, throttling and CORS in settings |

Other documents in this folder:
- **`REPORT.md`**: the design report (token lifetimes, logout strategy, threat model, limitations).
- **`STUDY_GUIDE.md`**: how a request flows through the code, plus likely questions for the 1:1 discussion.
- **`docs/openapi.yaml`**: the API documentation as a file (it can also be imported into Postman).

---

## 1. Project structure

```
secure-auth-api/
├── manage.py               Django's command-line tool (migrate, runserver, test...)
├── requirements.txt        Python packages to install
├── .env.example            Template for your secrets. Copy it to .env
├── .gitignore              Keeps .env, the database and .venv out of git
├── demo_flow.py            Runs the whole API flow against your running server
├── config/                 The Django "project" (global configuration)
│   ├── settings.py         All settings: DRF, JWT, CORS, throttling, passwords
│   └── urls.py             Top-level URLs (/api/, /api/docs/, /django-admin/)
├── accounts/               Our Django "app": everything about users and auth
│   ├── models.py           Custom User model (email login, role, timestamps)
│   ├── serializers.py      ALL input validation (register, login, refresh, logout)
│   ├── views.py            Thin views: call a serializer, return a response
│   ├── permissions.py      IsAdmin / IsSpecialist (reusable role checks)
│   ├── exceptions.py       Custom exception handler (one error format)
│   ├── urls.py             The /api/... routes
│   ├── api_docs.py         Swagger descriptions and examples (docs only)
│   ├── admin.py            Shows users in the Django admin site
│   ├── tests.py            35 automated tests
│   └── migrations/         Database schema history (0001_initial = User table)
└── docs/openapi.yaml       Exported API documentation
```

## 2. Endpoints

| Method | URL | Who can call it | What it does |
|---|---|---|---|
| POST | `/api/auth/register/` | **Admin** (access token) | Creates a **Specialist** account |
| POST | `/api/auth/login/` | Anyone | Email + password → `access` + `refresh` tokens |
| POST | `/api/auth/token/refresh/` | Anyone with a refresh token | New `access` + **new** `refresh` (the old one is blacklisted) |
| POST | `/api/auth/logout/` | Logged-in user | Blacklists the refresh token sent in the body |
| GET | `/api/auth/me/` | Logged-in user | Returns your own profile |
| GET | `/api/admin/ping/` | **Admin** only | Sample protected endpoint |
| GET | `/api/specialist/ping/` | **Specialist** only | Sample protected endpoint |
| GET | `/api/health/` | Anyone | Shows that the server is running |
| GET | `/api/docs/` | Anyone (browser) | Swagger UI: interactive documentation |

Logged-in requests send the header `Authorization: Bearer <access token>`.

---

## 3. Run it on your computer, step by step

Each step has a **Windows** command and a **macOS / Linux** command. Run them in a terminal:
- **Windows:** open the folder in File Explorer, click the address bar, type `powershell` and press Enter.
  A terminal opens already inside the folder. (In VS Code: *Terminal → New Terminal*.)
- **macOS:** open *Terminal* and type `cd ` (with a space), drag the folder onto the window, press Enter.

### Step 1: Check Python (3.10 to 3.14)

```bash
# Windows
python --version
# macOS / Linux
python3 --version
```
You should see something like `Python 3.12.x`, `3.13.x` or `3.14.x` (the tests pass on 3.11, 3.13 and 3.14).
If you get "not found", install Python from <https://www.python.org/downloads/>.
**On Windows, tick "Add python.exe to PATH"** on the first installer screen, then close and reopen the terminal.

### Step 2: Go into the project folder

```bash
cd path/to/secure-auth-api
```
Check that you are in the right place: the `dir` command (Windows) or `ls` (macOS/Linux) should list `manage.py`.

### Step 3: Create and activate a virtual environment

A virtual environment is a private box for this project's packages, so they don't mix with other projects.

```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```
When it works, your prompt starts with `(.venv)`.
**From now on, always activate it first when you open a new terminal** (just the second line).

> **Windows error "running scripts is disabled on this system"?** Run this once, answer `Y`, then try again:
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`
> (In the old *cmd* terminal, use `.venv\Scripts\activate.bat` instead.)

Inside the virtual environment, `python` works on every system (no need for `python3`).

### Step 4: Install the packages

```bash
pip install -r requirements.txt
```
This takes about a minute and ends with `Successfully installed ...`.

### Step 5: Create your `.env` file (secrets)

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```
Now generate two random secrets. Run this command **twice**, and you get a different value each time:
```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```
Open `.env` in any text editor (VS Code, Notepad...) and paste:
- the first value after `DJANGO_SECRET_KEY=`
- the second value after `JWT_SIGNING_KEY=`

No spaces and no quotes around the values. Save the file. Leave the other lines as they are.

### Step 6: Create the database tables

```bash
python manage.py migrate
```
This creates `db.sqlite3` and lists many lines ending in `OK` (the user table, the token blacklist tables, and others).

### Step 7: Create the first Admin

```bash
python manage.py createsuperuser
```
It asks for:
1. **Email**: for example `admin@example.com`
2. **Password**: **nothing appears on screen while you type. This is normal.** Type it and press Enter.
3. **Password (again)**

Use a strong password (8+ characters, not common, not only numbers, not similar to the email), for example `Admin-Strong-Pass-2026`.
If you see `Bypass password validation and create user anyway? [y/N]`, type `N` and choose a stronger one.

This account gets `role = ADMIN` automatically (see `create_superuser` in `accounts/models.py`).

### Step 8 (optional but recommended): Run the automated tests

```bash
python manage.py test
```
After about 20 seconds you should see `Ran 35 tests in ...s` and then `OK`. The tests use their own temporary
database, so they never touch your real data.

### Step 9: Start the server

```bash
python manage.py runserver
```
You see `Starting development server at http://127.0.0.1:8000/`.
**Leave this terminal open**: the server runs as long as it is open. Press `Ctrl + C` to stop it.

Check it in your browser:
- <http://127.0.0.1:8000/api/health/>: shows `{"status": "ok"}`
- <http://127.0.0.1:8000/api/docs/>: the Swagger documentation page

### Step 10: Try the whole flow

Pick one or more of the three ways below.

**A) The demo script (easiest, works on every system).** Open a **second** terminal, go to the folder,
activate the virtual environment (Step 3, second line), then:
```bash
python demo_flow.py
```
Type your Admin email and password. It runs 13 steps (register, login, ping, refresh, logout, error cases),
and every line should start with `[OK  ]`. Login is limited to 5 attempts per minute, so wait a minute before running it again.

**B) Swagger in the browser** at <http://127.0.0.1:8000/api/docs/>:
1. Open **POST /api/auth/login/**, click **Try it out**, enter your admin email and password, and click **Execute**.
2. Copy the `access` value from the response (the long text, without the quotes).
3. Click **Authorize** (top right), paste the value, click **Authorize**, then **Close**.
4. Now try **POST /api/auth/register/** to create a Specialist, **GET /api/admin/ping/**, and the other endpoints.

**C) curl commands**: see section 6 below.

---

## 4. Environment variables (`.env`)

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | **yes** | none | Django's secret, used for signing sessions and similar things |
| `JWT_SIGNING_KEY` | **yes** | none | Secret used to sign JWTs (HS256). Kept separate from SECRET_KEY |
| `DJANGO_DEBUG` | no | `False` | `True` only on your own computer (detailed error pages) |
| `DJANGO_ALLOWED_HOSTS` | no | `localhost,127.0.0.1` | Host names the server answers to |
| `CORS_ALLOWED_ORIGINS` | no | `http://localhost:3000,http://localhost:5173` | Frontend URLs allowed to call the API from a browser |
| `JWT_ACCESS_MINUTES` | no | `10` | Access token lifetime in minutes |
| `JWT_REFRESH_DAYS` | no | `1` | Refresh token lifetime in days |
| `THROTTLE_LOGIN_RATE` | no | `5/minute` | Maximum login attempts per IP address |
| `THROTTLE_REGISTER_RATE` | no | `10/minute` | Maximum registrations per Admin |

If a required variable is missing, Django stops at startup with a message that names it.
**Never commit `.env`**: it is already listed in `.gitignore`. `.env.example` (with no real secrets) is what goes to git.

## 5. How the first Admin is created, and who can register

- The first Admin is created with Django's built-in management command `python manage.py createsuperuser`.
  It asks for the password **hidden** (so the password never ends up in your shell history), runs all the password validators, and our
  `UserManager.create_superuser` sets `role=ADMIN`.
- `POST /api/auth/register/` is **Admin-only** and always creates a **Specialist**. A client can never
  choose its own role: the serializer only accepts `email`, `full_name` and `password`, so anything else
  (`"role": "ADMIN"`, `"is_staff": true`) is ignored. The tests check this.

---

## 6. Sample curl commands

These use **bash** syntax (macOS, Linux, or **Git Bash** on Windows). For Windows PowerShell, see the next block.
Replace the email and password with your own.

```bash
# 1) Log in as Admin. Copy the "access" and "refresh" values from the answer.
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "Admin-Strong-Pass-2026"}'
# -> 200 {"refresh": "eyJ...", "access": "eyJ..."}

# Save the token in a variable so you don't paste it every time:
ACCESS="paste-the-access-token-here"

# 2) Register a Specialist (Admin token). "role": "ADMIN" is ignored on purpose.
curl -X POST http://127.0.0.1:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ACCESS" \
  -d '{"email": "sara@example.com", "full_name": "Sara Khalil", "password": "Blue-Falcon-2026", "role": "ADMIN"}'
# -> 201 {"id": 2, "email": "sara@example.com", "role": "SPECIALIST", ...}

# 3) Protected endpoints
curl http://127.0.0.1:8000/api/admin/ping/ -H "Authorization: Bearer $ACCESS"
# -> 200 {"message": "pong: hello Admin admin@example.com"}
curl http://127.0.0.1:8000/api/specialist/ping/ -H "Authorization: Bearer $ACCESS"
# -> 403 {"error": {"code": "permission_denied", ...}}
curl http://127.0.0.1:8000/api/admin/ping/
# -> 401 {"error": {"code": "not_authenticated", ...}}

# 4) Refresh: you get a NEW access token AND a NEW refresh token
REFRESH="paste-the-refresh-token-here"
curl -X POST http://127.0.0.1:8000/api/auth/token/refresh/ \
  -H "Content-Type: application/json" \
  -d "{\"refresh\": \"$REFRESH\"}"
# -> 200 {"access": "...", "refresh": "..."}   (run it again with the OLD one -> 401 "Token is blacklisted")

# 5) Logout: send the NEWEST refresh token
NEW_REFRESH="paste-the-new-refresh-token-here"
curl -X POST http://127.0.0.1:8000/api/auth/logout/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ACCESS" \
  -d "{\"refresh\": \"$NEW_REFRESH\"}"
# -> 200 {"message": "Logged out successfully."}

# 6) Error cases
curl -X POST http://127.0.0.1:8000/api/auth/login/ -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "wrong"}'
# -> 401 {"error": {"code": "authentication_failed", "message": "Invalid email or password.", "fields": {}}}
curl -X POST http://127.0.0.1:8000/api/auth/register/ -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ACCESS" -d '{"email": "bad", "password": "123"}'
# -> 400 {"error": {"code": "validation_error", "fields": {"email": [...], "password": [...]}}}
```

**Windows PowerShell version** (PowerShell's own `curl` works differently, so we use `Invoke-RestMethod`):
```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/auth/login/ `
  -ContentType "application/json" `
  -Body '{"email": "admin@example.com", "password": "Admin-Strong-Pass-2026"}'
$access = $login.access
$headers = @{ Authorization = "Bearer $access" }

Invoke-RestMethod -Uri http://127.0.0.1:8000/api/admin/ping/ -Headers $headers

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/auth/register/ -Headers $headers `
  -ContentType "application/json" `
  -Body '{"email": "sara@example.com", "full_name": "Sara Khalil", "password": "Blue-Falcon-2026"}'

$body = @{ refresh = $login.refresh } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/auth/logout/ -Headers $headers `
  -ContentType "application/json" -Body $body
```
(For an error answer, PowerShell shows a red error message containing the JSON. That is expected.)

---

## 7. Error format and error codes

Every error from the API has the same shape:
```json
{"error": {"code": "validation_error", "message": "Some fields are invalid.", "fields": {"email": ["Enter a valid email address."]}}}
```
`fields` is filled only for validation errors. Otherwise it is `{}`.

| HTTP | `code` | When |
|---|---|---|
| 400 | `validation_error` | Missing or invalid field, weak password, **duplicate email**, bad or reused refresh token at logout |
| 400 | `parse_error` | The body is not valid JSON |
| 401 | `not_authenticated` | No `Authorization` header |
| 401 | `token_not_valid` | Token is invalid, expired, the wrong type, or blacklisted |
| 401 | `authentication_failed` | Wrong email or password, inactive account, or deactivated or deleted user |
| 403 | `permission_denied` | Logged in, but your role is not allowed here |
| 404 | `not_found` | Unknown URL |
| 405 | `method_not_allowed` | For example, GET on the login URL |
| 429 | `throttled` | Too many login or register attempts. Wait and retry |
| 500 | `server_error` | Unexpected bug. Details are logged on the server, never sent to the client |

**Duplicates return 400** (not 409), with the message under `fields.email`, so the client handles all
input problems the same way. Registration is Admin-only, so this does not reveal registered emails to the public.

## 8. JWT settings explained

| Setting | Value | Why |
|---|---|---|
| `ACCESS_TOKEN_LIFETIME` | 10 minutes | If an access token is stolen, it is useful only briefly |
| `REFRESH_TOKEN_LIFETIME` | 1 day | The user stays logged in without typing the password again |
| `ROTATE_REFRESH_TOKENS` | `True` | Each refresh returns a new refresh token |
| `BLACKLIST_AFTER_ROTATION` | `True` | The old refresh token is blacklisted, so each one works only once |
| `ALGORITHM` / `SIGNING_KEY` | HS256 / `JWT_SIGNING_KEY` | HMAC signature with a server-only secret |
| `CHECK_USER_IS_ACTIVE` | `True` | Tokens of deactivated users stop working |
| Authentication class | `JWTAuthentication` | Reads `Authorization: Bearer <token>` |
| Default permission | `IsAuthenticated` | Secure by default. Public views opt out explicitly |

What an access token contains (decode one at <https://jwt.io> to see for yourself):
```json
{"token_type": "access", "exp": 1796762799, "iat": 1796762199, "jti": "68a1...", "user_id": "1", "role": "ADMIN"}
```
The token is **signed, not encrypted**. Anyone can read it, but nobody can change it without the key.
Roles are still checked on the server against the database (see `accounts/permissions.py`).

---

## 9. Upload to VibeLearn and GitHub

**VibeLearn:** join the lab with the code from your instructor and upload the project files.
Upload everything **except** `.venv/`, `.env`, `db.sqlite3` and `__pycache__/` folders.

**GitHub (with a meaningful commit history).** Create an empty repository on github.com (no README), then run
these commands from the project folder. Each commit adds one logical piece:
```bash
git init
git add .gitignore requirements.txt .env.example manage.py config/
git commit -m "Set up Django project with DRF, SimpleJWT, CORS and env-based settings"
git add accounts/__init__.py accounts/apps.py accounts/models.py accounts/admin.py accounts/migrations/
git commit -m "Add custom User model with email login, roles and timestamps"
git add accounts/serializers.py accounts/permissions.py accounts/views.py accounts/urls.py
git commit -m "Add register, login, refresh, logout and role-protected ping endpoints"
git add accounts/exceptions.py accounts/api_docs.py docs/
git commit -m "Add consistent error handler and OpenAPI documentation"
git add accounts/tests.py demo_flow.py
git commit -m "Add automated tests and demo script for all flows"
git add README.md REPORT.md STUDY_GUIDE.md
git commit -m "Add README, design report and study guide"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPO.git
git push -u origin main
```
Before the first commit, run `git status` and check that `.env` and `db.sqlite3` are **not** listed.
If git asks who you are, run `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"` first.

---

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| `ImproperlyConfigured: Environment variable DJANGO_SECRET_KEY is missing` | You skipped Step 5, or `.env` is not next to `manage.py`, or it was saved as `.env.txt` |
| `ModuleNotFoundError: No module named 'django'` | The virtual environment is not active. Run the activate command from Step 3 |
| `no such table: accounts_user` | Run `python manage.py migrate` (Step 6) |
| `Invalid email or password.` but you're sure it's right | Check the email you used in `createsuperuser`, or create a new one |
| `429 throttled` | You tried to log in more than 5 times in a minute. Wait 60 seconds |
| `token_not_valid` ... `Token is expired` | Access tokens last 10 minutes. Log in again or call refresh |
| `Token is blacklisted` | You used an old refresh token (after a refresh or logout). Use the newest one |
| `That port is already in use` | Another server is running. Close it, or run `python manage.py runserver 8001` |
| Forgot the admin password | `python manage.py changepassword admin@example.com` |
| Start over with an empty database | Stop the server, delete `db.sqlite3`, then repeat Steps 6 and 7 |

The Django admin site is at <http://127.0.0.1:8000/django-admin/> (log in with your Admin account). There
you can see users, deactivate one, and look at *Token Blacklist → Blacklisted tokens*.
