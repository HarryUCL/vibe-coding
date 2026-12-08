from django.urls import path

from .views import LoginView, LogoutView, MeView, RegisterView, SessionView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("session/", SessionView.as_view(), name="auth-session"),
]
