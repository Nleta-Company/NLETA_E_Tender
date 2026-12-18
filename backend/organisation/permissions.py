from rest_framework.permissions import BasePermission


class IsOrganisationUser(BasePermission):
    message = 'This API is available only to Organisation accounts.'

    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            getattr(request.user, 'role', None) == 'organisation'
        )
