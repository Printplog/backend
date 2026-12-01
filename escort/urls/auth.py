from django.urls import path

from escort.views import auth

urlpatterns = [
    path("auth/csrf/", auth.CsrfView.as_view(), name="auth-csrf"),
    path("auth/signup/", auth.SignupView.as_view(), name="auth-signup"),
    path("auth/login/", auth.LoginView.as_view(), name="auth-login"),
    path("auth/token-login/", auth.TokenLoginView.as_view(), name="auth-token-login"),
    path("auth/logout/", auth.LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", auth.MeView.as_view(), name="auth-me"),
    path("auth/sessions/", auth.SessionsView.as_view(), name="auth-sessions"),
    path("auth/logout-others/", auth.LogoutOthersView.as_view(), name="auth-logout-others"),
    path("auth/password/change/", auth.PasswordChangeView.as_view(), name="auth-password-change"),
    path("auth/password/forgot/", auth.PasswordForgotView.as_view(), name="auth-password-forgot"),
    path("auth/password/reset/", auth.PasswordResetView.as_view(), name="auth-password-reset"),
    path("auth/verify-email/", auth.VerifyEmailView.as_view(), name="auth-verify-email"),
    path("auth/verify-email/resend/", auth.ResendVerificationView.as_view(), name="auth-verify-email-resend"),
]
