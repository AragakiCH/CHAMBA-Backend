from django.urls import path

from . import views

urlpatterns = [
    path("categorias", views.CategoriasView.as_view(), name="categorias"),
]
