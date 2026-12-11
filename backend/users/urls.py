from django.urls import path

from users import views

urlpatterns = [
    path("me", views.me, name="auth-me"),
    path("signup", views.signup, name="auth-signup"),
    path("login", views.login_view, name="auth-login"),
    path("logout", views.logout_view, name="auth-logout"),
    path("csrf", views.csrf, name="auth-csrf"),
    path("github/login", views.github_login, name="auth-github-login"),
    path("github/callback", views.github_callback, name="auth-github-callback"),
]
