"""
The custom user model.

We log in with EMAIL (no username), and every user has a ROLE: ADMIN or SPECIALIST.

Why a custom model from day one? Django's docs recommend it: the user table is
referenced by many other tables, so swapping it after the first `migrate` is very
painful. Starting with our own model means we can add fields later with a normal migration.
"""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    """Knows how to create users. `create_user` is the ONLY place a password gets set."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        # set_password() HASHES the password (PBKDF2 by default). The plain text is never stored.
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """Used by `python manage.py createsuperuser` to make the first Admin."""
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)       # may open the Django admin site
        extra_fields.setdefault("is_superuser", True)   # has every Django permission
        return self.create_user(email, password, **extra_fields)

    def get_by_natural_key(self, email):
        """Used at login. `iexact` makes the email case-insensitive (Ali@x.com == ali@x.com)."""
        return self.get(email__iexact=email)


class User(AbstractBaseUser, PermissionsMixin):
    """
    AbstractBaseUser gives us: password (hashed), last_login, and the password helpers.
    PermissionsMixin gives us: is_superuser, groups, user_permissions.
    We add the rest ourselves.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        SPECIALIST = "SPECIALIST", "Specialist"

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SPECIALIST)

    is_active = models.BooleanField(default=True)   # False = account disabled, cannot log in
    is_staff = models.BooleanField(default=False)   # True = may open the Django admin site

    created_at = models.DateTimeField(auto_now_add=True)  # set once, when the row is created
    updated_at = models.DateTimeField(auto_now=True)      # updated on every save

    objects = UserManager()

    USERNAME_FIELD = "email"   # the field used to log in
    REQUIRED_FIELDS = []       # extra fields `createsuperuser` asks for (email + password are automatic)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.email} ({self.role})"

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_specialist(self):
        return self.role == self.Role.SPECIALIST
