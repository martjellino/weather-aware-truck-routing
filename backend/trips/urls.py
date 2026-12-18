from django.urls import path

from trips.views import GeocodeView, HealthView, HeatmapView, TripsView

urlpatterns = [
    path("health", HealthView.as_view()),
    path("geocode", GeocodeView.as_view()),
    path("trips", TripsView.as_view()),
    path("trips/<str:trip_id>/heatmap", HeatmapView.as_view()),
]
