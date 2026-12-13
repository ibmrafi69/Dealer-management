from django.urls import path
from . import views

urlpatterns = [
    path("signup/", views.signup_view, name="signup"),
    path("verify-email/", views.verify_email_view, name="verify-email"),
    path("login/", views.login_view, name="login"),
    path("login/otp/", views.login_otp_view, name="login-otp"),
    path("google/login/", views.google_login_view, name="google-login"),
    path("google/callback/", views.google_callback_view, name="google-callback"),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile_view, name="user-profile"),
    path("change-password/", views.change_password_view, name="change-password"),
    path("workspaces/", views.workspace_settings_view, name="workspace-settings"),
]
