from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

# Las rutas de la API van sin barra final, como en el documento técnico.
router = SimpleRouter(trailing_slash=False, use_regex_path=False)
router.register("direcciones", views.DireccionViewSet, basename="direcciones")

urlpatterns = [
    path("auth/otp/solicitar", views.SolicitarOtpView.as_view(), name="auth-otp-solicitar"),
    path("auth/otp/verificar", views.VerificarOtpView.as_view(), name="auth-otp-verificar"),
    path("auth/sesion/renovar", views.RenovarSesionView.as_view(), name="auth-sesion-renovar"),
    path("yo", views.YoView.as_view(), name="yo"),
    path("dispositivos", views.DispositivosView.as_view(), name="dispositivos"),
    path("dispositivos/<uuid:dispositivo_id>", views.DispositivoView.as_view(), name="dispositivo"),
    path("consentimientos", views.ConsentimientosView.as_view(), name="consentimientos"),
    path("consentimientos/<str:tipo>", views.ConsentimientoView.as_view(), name="consentimiento"),
    *router.urls,
]
