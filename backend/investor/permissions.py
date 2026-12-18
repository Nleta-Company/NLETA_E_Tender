from rest_framework.permissions import BasePermission


class IsInvestorUser(BasePermission):
    message = 'This API is available only to verified Investor accounts.'

    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            getattr(request.user, 'role', None) == 'investor'
        )
