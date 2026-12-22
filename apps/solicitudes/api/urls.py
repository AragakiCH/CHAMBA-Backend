from django.urls import path

from . import views

urlpatterns = [
    path("categorias", views.CategoriasView.as_view(), name="categorias"),
    # --- el cliente
    path("solicitudes", views.SolicitudesView.as_view(), name="solicitudes"),
    path("solicitudes/<uuid:solicitud_id>", views.SolicitudView.as_view(), name="solicitud"),
    path(
        "solicitudes/<uuid:solicitud_id>/pago-simulado",
        views.PagoSimuladoView.as_view(),
        name="solicitudes-pago-simulado",
    ),
    # --- cliente, técnico asignado u Operaciones
    path(
        "solicitudes/<uuid:solicitud_id>/cancelar",
        views.CancelarView.as_view(),
        name="solicitudes-cancelar",
    ),
    path(
        "solicitudes/fotos/<uuid:foto_id>/archivo",
        views.ArchivoDeFotoView.as_view(),
        name="solicitudes-foto-archivo",
    ),
    # --- el técnico antes del match
    path("radar", views.RadarView.as_view(), name="radar"),
    path("radar/<uuid:solicitud_id>", views.SolicitudDelRadarView.as_view(), name="radar-ver"),
    # --- el técnico asignado
    path("trabajos", views.TrabajosView.as_view(), name="trabajos"),
    path("trabajos/<uuid:solicitud_id>", views.TrabajoView.as_view(), name="trabajo"),
    path("solicitudes/<uuid:solicitud_id>/salir", views.SalirView.as_view(), name="trabajos-salir"),
    path(
        "solicitudes/<uuid:solicitud_id>/llegar", views.LlegarView.as_view(), name="trabajos-llegar"
    ),
    path(
        "solicitudes/<uuid:solicitud_id>/iniciar",
        views.IniciarView.as_view(),
        name="trabajos-iniciar",
    ),
    path(
        "solicitudes/<uuid:solicitud_id>/fotos",
        views.FotosDeTrabajoView.as_view(),
        name="trabajos-fotos",
    ),
    path(
        "solicitudes/<uuid:solicitud_id>/terminar",
        views.TerminarView.as_view(),
        name="trabajos-terminar",
    ),
]
