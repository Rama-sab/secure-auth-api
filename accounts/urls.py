from django.urls import path

from . import views

urlpatterns = [
    # Authentication
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/token/refresh/", views.RefreshView.as_view(), name="token_refresh"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("auth/me/", views.MeView.as_view(), name="me"),
    # Role demo endpoints
    path("admin/ping/", views.AdminPingView.as_view(), name="admin_ping"),
    path("specialist/ping/", views.SpecialistPingView.as_view(), name="specialist_ping"),
    # System
    path("health/", views.HealthView.as_view(), name="health"),
]
