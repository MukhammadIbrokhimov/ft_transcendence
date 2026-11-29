from django.urls import path

from users import views

urlpatterns = [
    path("friends", views.friend_list_view, name="friend-list"),
    path("friends/<int:user_id>", views.friend_view, name="friends"),
]
