from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from users import views as user_views

urlpatterns = [
    path("api/admin/", admin.site.urls),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/auth/", include("users.urls")),
    path("api/users/", include("users.profile_urls")),
    path("api/leaderboard", user_views.leaderboard, name="leaderboard"),
    path("api/users", user_views.user_search, name="user-search"),
    path("api/", include("core.urls")),
    path("api/", include("users.friends_urls")),
    path("api/", include("users.tournament_urls")),
]
