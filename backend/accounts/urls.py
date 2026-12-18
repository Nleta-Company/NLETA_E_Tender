from django.urls import path

from . import views

urlpatterns = [
    path('csrf/', views.csrf_token, name='auth-csrf'),
    path('register/', views.register, name='auth-register'),
    path('verify-otp/', views.verify_otp, name='auth-verify-otp'),
    path('resend-otp/', views.resend_otp, name='auth-resend-otp'),
    path('login/', views.login_view, name='auth-login'),
    path('logout/', views.logout_view, name='auth-logout'),
    path('session/', views.current_session, name='auth-session'),
    path('change-password/', views.change_password, name='auth-change-password'),
]
