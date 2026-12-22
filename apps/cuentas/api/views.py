"""Endpoints de cuentas. Cada vista valida la entrada, llama a un servicio y responde."""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun.api.serializers import ErrorSalida
from apps.cuentas import selectors, services

from .serializers import (
    TIPOS_DE_CONSENTIMIENTO,
    ConsentimientoEntrada,
    ConsentimientoSalida,
    DireccionSerializer,
    DispositivoEntrada,
    DispositivoSalida,
    MensajeSalida,
    PerfilEntrada,
    RenovarSesionEntrada,
    SesionSalida,
    SolicitarOtpEntrada,
    TokensSalida,
    UsuarioSalida,
    VerificarOtpEntrada,
)


# ------------------------------------------------------------------ ingreso (público)
class SolicitarOtpView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        operation_id="auth_otp_solicitar",
        tags=["auth"],
        request=SolicitarOtpEntrada,
        responses={200: MensajeSalida, 422: ErrorSalida, 429: ErrorSalida},
    )
    def post(self, request):
        """Envía un código de 6 dígitos por WhatsApp. Responde igual exista o no la cuenta."""
        entrada = SolicitarOtpEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.solicitar_otp(celular=entrada.validated_data["celular"])
        return Response({"mensaje": "Te enviamos un código por WhatsApp. Vence en 5 minutos."})


class VerificarOtpView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        operation_id="auth_otp_verificar",
        tags=["auth"],
        request=VerificarOtpEntrada,
        responses={200: SesionSalida, 403: ErrorSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Cambia el código por una sesión. Si el celular es nuevo, crea la cuenta."""
        entrada = VerificarOtpEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        sesion = services.verificar_otp(**entrada.validated_data)
        return Response(SesionSalida(sesion).data)


class RenovarSesionView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        operation_id="auth_sesion_renovar",
        tags=["auth"],
        request=RenovarSesionEntrada,
        responses={200: TokensSalida, 401: ErrorSalida},
    )
    def post(self, request):
        """Cambia el token de refresco por un par nuevo. Con 401, la app vuelve al ingreso."""
        entrada = RenovarSesionEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        tokens = services.renovar_sesion(refresco=entrada.validated_data["refresco"])
        return Response(TokensSalida(tokens).data)


# ------------------------------------------------------------------ perfil
class YoView(APIView):
    @extend_schema(operation_id="yo_ver", tags=["cuenta"], responses={200: UsuarioSalida})
    def get(self, request):
        """El usuario de la sesión."""
        return Response(UsuarioSalida(request.user).data)

    @extend_schema(
        operation_id="yo_actualizar",
        tags=["cuenta"],
        request=PerfilEntrada,
        responses={200: UsuarioSalida, 409: ErrorSalida, 422: ErrorSalida},
    )
    def patch(self, request):
        """Cambia nombre, documento, correo o distrito. Solo lo que se envía.

        Un técnico no puede cambiar su documento: responde 409 `documento_bloqueado`.
        """
        entrada = PerfilEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        usuario = services.actualizar_perfil(request.user, **entrada.validated_data)
        return Response(UsuarioSalida(usuario).data)


# ------------------------------------------------------------------ direcciones
@extend_schema_view(
    list=extend_schema(operation_id="direcciones_listar"),
    create=extend_schema(operation_id="direcciones_crear"),
    retrieve=extend_schema(operation_id="direcciones_ver"),
    partial_update=extend_schema(operation_id="direcciones_actualizar"),
    destroy=extend_schema(operation_id="direcciones_borrar"),
)
@extend_schema(tags=["cuenta"])
class DireccionViewSet(viewsets.ModelViewSet):
    """Tabla simple, sin reglas: CRUD directo. Cada usuario ve solo sus direcciones."""

    serializer_class = DireccionSerializer
    http_method_names = ["get", "post", "patch", "delete"]
    lookup_value_converter = "uuid"

    def get_queryset(self):
        return selectors.direcciones_de(self.request.user)

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)


# ------------------------------------------------------------------ dispositivos
class DispositivosView(APIView):
    @extend_schema(
        operation_id="dispositivos_registrar",
        tags=["cuenta"],
        request=DispositivoEntrada,
        responses={200: DispositivoSalida},
    )
    def post(self, request):
        """Registra el token de push de esta instalación. Repetirlo no duplica nada."""
        entrada = DispositivoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        dispositivo = services.registrar_dispositivo(request.user, **entrada.validated_data)
        return Response(DispositivoSalida(dispositivo).data)


class DispositivoView(APIView):
    @extend_schema(
        operation_id="dispositivos_quitar",
        tags=["cuenta"],
        responses={204: None, 404: ErrorSalida},
    )
    def delete(self, request, dispositivo_id):
        """La app lo llama al cerrar sesión para dejar de recibir push."""
        services.quitar_dispositivo(request.user, dispositivo_id=dispositivo_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ consentimientos
class ConsentimientosView(APIView):
    @extend_schema(
        operation_id="consentimientos_listar",
        tags=["cuenta"],
        responses={200: ConsentimientoSalida(many=True)},
    )
    def get(self, request):
        """Los consentimientos vigentes del usuario."""
        vigentes = selectors.consentimientos_vigentes(request.user)
        return Response(ConsentimientoSalida(vigentes, many=True).data)

    @extend_schema(
        operation_id="consentimientos_otorgar",
        tags=["cuenta"],
        request=ConsentimientoEntrada,
        responses={200: ConsentimientoSalida},
    )
    def post(self, request):
        """Otorga un consentimiento. Si ya estaba vigente, devuelve el mismo."""
        entrada = ConsentimientoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        consentimiento = services.otorgar_consentimiento(request.user, **entrada.validated_data)
        return Response(ConsentimientoSalida(consentimiento).data)


class ConsentimientoView(APIView):
    @extend_schema(
        operation_id="consentimientos_revocar",
        tags=["cuenta"],
        parameters=[
            OpenApiParameter("tipo", str, OpenApiParameter.PATH, enum=TIPOS_DE_CONSENTIMIENTO)
        ],
        responses={204: None, 404: ErrorSalida},
    )
    def delete(self, request, tipo):
        """Revoca un consentimiento vigente. Queda guardado con su fecha de revocación."""
        entrada = ConsentimientoEntrada(data={"tipo": tipo})
        entrada.is_valid(raise_exception=True)
        services.revocar_consentimiento(request.user, **entrada.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)
