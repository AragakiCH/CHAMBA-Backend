"""Montaje de rutas. Aquí no se define ningún endpoint: cada app trae los suyos en api/urls.py."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    # Una línea por app, a medida que cada etapa agrega sus endpoints.
    # Las rutas de la API van sin barra final: /api/v1/yo, no /api/v1/yo/.
    path("api/v1/", include("apps.comun.api.urls")),
    path("api/v1/", include("apps.cuentas.api.urls")),
    path("api/v1/", include("apps.solicitudes.api.urls")),
    path("api/v1/", include("apps.precios.api.urls")),
    path("api/v1/", include("apps.tecnicos.api.urls")),
    path("api/v1/", include("apps.ofertas.api.urls")),
    # Contrato OpenAPI (de aquí sale el cliente Dart) y su visor.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

if settings.DEBUG:
    # En desarrollo, Django sirve las fotos públicas. En producción lo hace el almacenamiento.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT / "publico")
