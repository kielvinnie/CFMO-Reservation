"""
URL configuration for the EagleSpace project.

Every page lives in the `reservations` app; see reservations/urls.py.
"""
from django.urls import include, path

urlpatterns = [
    path('', include('reservations.urls')),
]

# Friendly error pages (used when DEBUG = False).
handler404 = 'reservations.views.page_not_found'
handler500 = 'reservations.views.server_error'
