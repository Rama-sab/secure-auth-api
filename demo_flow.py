"""
demo_flow.py: walks through the whole API against a RUNNING server, step by step.

Use it in a SECOND terminal while `python manage.py runserver` is running:

    python demo_flow.py

It uses only Python's standard library (no extra install). It will ask for your Admin
email and password (the ones you gave to `createsuperuser`).
Note: login is limited to 5 attempts per minute. This script logs in 3 times,
so wait one minute before running it again.
"""

import getpass
import json
import random
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:8000"


def call(method, path, body=None, token=None):
    """Send one HTTP request and return (status_code, json_body)."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:          # 4xx / 5xx answers land here
        return error.code, json.loads(error.read() or b"{}")


def show(step, status, body, expected):
    mark = "OK  " if status == expected else "FAIL"
    text = json.dumps(body)
    print(f"[{mark}] {step}\n       -> {status} {text[:150]}{'...' if len(text) > 150 else ''}\n")


def main():
    print("== Secure Auth API demo ==\n")
    admin_email = input("Admin email: ").strip()
    admin_password = getpass.getpass("Admin password (hidden while typing): ")
    print()

    status, body = call("GET", "/api/health/")
    show("1. Server is up", status, body, 200)

    status, body = call("POST", "/api/auth/login/", {"email": admin_email, "password": admin_password})
    show("2. Admin logs in", status, body, 200)
    if status != 200:
        print("Stopping: check the admin email/password, or wait a minute if you got 429.")
        return
    admin_access = body["access"]

    spec_email = f"specialist{random.randint(1000, 9999)}@example.com"
    spec_password = "Blue-Falcon-2026"
    status, body = call(
        "POST", "/api/auth/register/",
        {"email": spec_email, "full_name": "Demo Specialist", "password": spec_password,
         "role": "ADMIN", "is_staff": True},   # <- privilege-escalation attempt: must be ignored
        token=admin_access,
    )
    show("3. Admin registers a Specialist (body tries role=ADMIN; result must say SPECIALIST)", status, body, 201)

    status, body = call("POST", "/api/auth/register/", {"email": "bad", "password": "123"}, token=admin_access)
    show("4. Register with bad email + weak password -> field errors", status, body, 400)

    status, body = call("POST", "/api/auth/login/", {"email": spec_email, "password": "wrong-password"})
    show("5. Wrong password -> generic 401 (same message as unknown email)", status, body, 401)

    status, body = call("POST", "/api/auth/login/", {"email": spec_email, "password": spec_password})
    show("6. Specialist logs in", status, body, 200)
    spec_access, spec_refresh = body["access"], body["refresh"]

    status, body = call("GET", "/api/specialist/ping/", token=spec_access)
    show("7. Specialist -> /api/specialist/ping/", status, body, 200)

    status, body = call("GET", "/api/admin/ping/", token=spec_access)
    show("8. Specialist -> /api/admin/ping/ (wrong role -> 403)", status, body, 403)

    status, body = call("GET", "/api/admin/ping/")
    show("9. No token -> 401", status, body, 401)

    status, body = call("POST", "/api/auth/token/refresh/", {"refresh": spec_refresh})
    show("10. Refresh -> new access + NEW refresh (rotation)", status, body, 200)
    new_refresh = body.get("refresh")

    status, body = call("POST", "/api/auth/token/refresh/", {"refresh": spec_refresh})
    show("11. Re-use the OLD refresh token -> 401 (blacklisted)", status, body, 401)

    status, body = call("POST", "/api/auth/logout/", {"refresh": new_refresh}, token=spec_access)
    show("12. Logout (blacklists the refresh token)", status, body, 200)

    status, body = call("POST", "/api/auth/token/refresh/", {"refresh": new_refresh})
    show("13. Refresh after logout -> 401", status, body, 401)

    print("Done. Every line should start with [OK  ].")


if __name__ == "__main__":
    main()
