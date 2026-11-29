"""Role-based permissions. Always enforced server-side, whatever the UI shows."""

from rest_framework.permissions import BasePermission

from .models import Role


class IsModeratorOrAdmin(BasePermission):
    message = "Moderator or administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in (Role.MODERATOR, Role.ADMIN))


class IsAdmin(BasePermission):
    message = "Administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == Role.ADMIN)
