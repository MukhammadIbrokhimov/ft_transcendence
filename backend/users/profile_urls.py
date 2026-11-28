from django.urls import path

from users import views

urlpatterns = [
    path("me", views.update_profile, name="users-me"),
]
