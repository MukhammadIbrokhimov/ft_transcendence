from django.urls import path

from users import views

urlpatterns = [
    path("me", views.me, name="auth-me"),
    path("signup", views.signup, name="auth-signup"),
]
