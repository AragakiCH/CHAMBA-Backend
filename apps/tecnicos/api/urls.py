from django.urls import path

from . import views

urlpatterns = [
    # --- el técnico sobre su propia cuenta
    path("tecnicos/registro", views.RegistroView.as_view(), name="tecnicos-registro"),
    path("tecnicos/examen", views.ExamenView.as_view(), name="tecnicos-examen"),
    path("tecnicos/yo", views.MiCuentaView.as_view(), name="tecnicos-yo"),
    path("tecnicos/yo/conexion", views.ConexionView.as_view(), name="tecnicos-yo-conexion"),
    path(
        "tecnicos/yo/documentos", views.MisDocumentosView.as_view(), name="tecnicos-yo-documentos"
    ),
    path("tecnicos/yo/portafolio", views.MiPortafolioView.as_view(), name="tecnicos-yo-portafolio"),
    path(
        "tecnicos/yo/portafolio/<uuid:foto_id>",
        views.MiFotoView.as_view(),
        name="tecnicos-yo-foto",
    ),
    # --- documentos privados: Operaciones y el técnico dueño
    path(
        "tecnicos/documentos/<uuid:documento_id>/archivo",
        views.ArchivoDeDocumentoView.as_view(),
        name="tecnicos-documento-archivo",
    ),
    path(
        "tecnicos/documentos/<uuid:documento_id>/revision",
        views.RevisionDeDocumentoView.as_view(),
        name="tecnicos-documento-revision",
    ),
    # --- Operaciones
    path("tecnicos", views.TecnicosView.as_view(), name="tecnicos"),
    path("tecnicos/<uuid:tecnico_id>", views.TecnicoView.as_view(), name="tecnico"),
    path("tecnicos/<uuid:tecnico_id>/aprobar", views.AprobarView.as_view(), name="tecnico-aprobar"),
    path(
        "tecnicos/<uuid:tecnico_id>/rechazar", views.RechazarView.as_view(), name="tecnico-rechazar"
    ),
    path(
        "tecnicos/<uuid:tecnico_id>/suspender",
        views.SuspenderView.as_view(),
        name="tecnico-suspender",
    ),
    path(
        "tecnicos/<uuid:tecnico_id>/reactivar",
        views.ReactivarView.as_view(),
        name="tecnico-reactivar",
    ),
    path("tecnicos/<uuid:tecnico_id>/nivel", views.NivelView.as_view(), name="tecnico-nivel"),
    path("tecnicos/<uuid:tecnico_id>/strikes", views.StrikesView.as_view(), name="tecnico-strikes"),
    # --- cualquier usuario con sesión
    path(
        "tecnicos/<uuid:tecnico_id>/perfil",
        views.PerfilPublicoView.as_view(),
        name="tecnico-perfil",
    ),
]
