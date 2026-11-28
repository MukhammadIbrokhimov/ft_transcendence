from django.urls import path

from users import views

urlpatterns = [
    path("me", views.update_profile, name="users-me"),
    path("<int:user_id>/matches", views.match_history, name="user-match-history"),
]
