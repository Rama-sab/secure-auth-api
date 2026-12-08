"""
Reusable role permissions.

IMPORTANT: we check `request.user.role`, NOT the "role" claim inside the token.
`request.user` is loaded FROM THE DATABASE on every request by JWTAuthentication
(using the user_id in the token). So if an Admin is demoted, the change applies
immediately, even while their old token (which still says "ADMIN") is valid.

What the client sees:
- no token / bad token   -> 401 (DRF raises NotAuthenticated / InvalidToken)
- valid token, wrong role -> 403 (has_permission returns False)
"""

from rest_framework.permissions import BasePermission

from .models import User


class HasRole(BasePermission):
    """Base class: allow the request only if the logged-in user has `required_role`."""

    required_role = None

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == self.required_role)


class IsAdmin(HasRole):
    required_role = User.Role.ADMIN
    message = "Only Admin users can access this resource."


class IsSpecialist(HasRole):
    required_role = User.Role.SPECIALIST
    message = "Only Specialist users can access this resource."
