from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("plan-route/", views.plan_route, name="plan-route"),
]
