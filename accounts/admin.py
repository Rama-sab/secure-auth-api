"""
Registers our User model in Django's admin site (http://127.0.0.1:8000/django-admin/).
Useful to look at users, deactivate one, or see blacklisted tokens.
The password field is read-only here: it only ever shows the HASH, never the password.
"""

from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "email", "full_name", "role", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("email", "full_name")
    readonly_fields = ("password", "last_login", "created_at", "updated_at")
    fields = (
        "email", "full_name", "role", "is_active", "is_staff", "is_superuser",
        "password", "last_login", "created_at", "updated_at",
    )
