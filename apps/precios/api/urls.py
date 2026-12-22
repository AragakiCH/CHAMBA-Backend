from django.urls import path

from . import views

urlpatterns = [
    path("precios/cotizar", views.CotizarView.as_view(), name="precios-cotizar"),
    path("precios/parametros", views.ParametrosView.as_view(), name="precios-parametros"),
]
