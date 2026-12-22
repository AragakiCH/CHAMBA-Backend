from django.urls import path

from . import views

urlpatterns = [
    path(
        "solicitudes/<uuid:solicitud_id>/ofertas",
        views.OfertasDeSolicitudView.as_view(),
        name="ofertas-de-solicitud",
    ),
    path("ofertas", views.MisOfertasView.as_view(), name="ofertas-mias"),
    path(
        "ofertas/<uuid:oferta_id>/confirmar",
        views.ConfirmarOfertaView.as_view(),
        name="ofertas-confirmar",
    ),
    path(
        "ofertas/<uuid:oferta_id>/elegir", views.ElegirOfertaView.as_view(), name="ofertas-elegir"
    ),
    path(
        "solicitudes/<uuid:solicitud_id>/ampliaciones",
        views.AmpliacionesView.as_view(),
        name="ampliaciones-pedir",
    ),
    path(
        "ampliaciones/<uuid:ampliacion_id>/respuesta",
        views.RespuestaDeAmpliacionView.as_view(),
        name="ampliaciones-responder",
    ),
]
