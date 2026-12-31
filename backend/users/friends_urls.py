from django.urls import path

from users import views

urlpatterns = [
    path("friends", views.friend_list_view, name="friend-list"),
    path("friends/<int:user_id>", views.friend_view, name="friends"),
    path("friends/requests", views.friend_requests_view, name="friend-requests"),
    path(
        "friends/requests/<int:user_id>/accept",
        views.friend_request_accept,
        name="friend-request-accept",
    ),
    path(
        "friends/requests/<int:user_id>/decline",
        views.friend_request_decline,
        name="friend-request-decline",
    ),
]
