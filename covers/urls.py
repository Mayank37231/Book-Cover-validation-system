from django.urls import path

from . import views

urlpatterns = [
    path("covers/", views.cover_page, name="cover_page"),
    path("api/covers/validate", views.validate_cover_api, name="validate_cover_api"),
    path("api/covers/results", views.cover_results_api, name="cover_results_api"),
]
