from rest_framework.permissions import BasePermission


class IsAdminUser(BasePermission):
    message = 'This API is available only to authorised Admin accounts.'

    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            getattr(request.user, 'role', None) == 'admin'
        )
