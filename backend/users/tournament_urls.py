from django.urls import path

from users import views

urlpatterns = [
    path("tournaments", views.tournament_list_create, name="tournament-list-create"),
    path("tournaments/<int:tournament_id>/join", views.tournament_join, name="tournament-join"),
    path("tournaments/<int:tournament_id>/start", views.tournament_start, name="tournament-start"),
    path("tournaments/<int:tournament_id>", views.tournament_detail, name="tournament-detail"),
]
