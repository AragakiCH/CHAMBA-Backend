"""Endpoints de la subasta y de las ampliaciones."""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun.api.serializers import ErrorSalida
from apps.comun.permisos import EsCliente, EsTecnico, solo_roles
from apps.comun.roles import Rol
from apps.ofertas import selectors, services
from apps.solicitudes import selectors as solicitudes
from apps.tecnicos import selectors as tecnicos

from .serializers import (
    AmpliacionEntrada,
    AmpliacionSalida,
    MiOfertaSalida,
    OfertaEntrada,
    OfertaSalida,
    RespuestaDeAmpliacionEntrada,
)

CLIENTE = ["cliente: solicitudes"]
RADAR = ["tecnico: radar"]
TRABAJOS = ["tecnico: trabajos"]


class OfertasDeSolicitudView(APIView):
    """Las ofertas de una solicitud: el cliente las lee y el técnico envía la suya."""

    permission_classes = [solo_roles(Rol.CLIENTE, Rol.TECNICO)]

    @extend_schema(
        operation_id="ofertas_de_solicitud",
        tags=CLIENTE,
        responses={200: OfertaSalida(many=True), 403: ErrorSalida, 404: ErrorSalida},
    )
    def get(self, request, solicitud_id):
        """Las ofertas que recibió mi solicitud, de la más barata a la más cara.

        Las que están `desactualizada` no se pueden elegir hasta que el técnico las confirme.
        """
        self._exigir(request, EsCliente)
        solicitud = solicitudes.solicitud_de_cliente(request.user, solicitud_id)
        ofertas = selectors.ofertas_de_solicitud(solicitud.id)
        return Response(OfertaSalida(ofertas, many=True).data)

    @extend_schema(
        operation_id="ofertas_enviar",
        tags=RADAR,
        request=OfertaEntrada,
        responses={
            201: MiOfertaSalida,
            403: ErrorSalida,
            404: ErrorSalida,
            409: ErrorSalida,
            422: ErrorSalida,
        },
    )
    def post(self, request, solicitud_id):
        """Envío mi oferta: mi neto y en cuánto llego. Si ya tenía una, esta la reemplaza.

        El total que verá el cliente se calcula aquí, con mi nivel, y no cambia después.
        """
        self._exigir(request, EsTecnico)
        entrada = OfertaEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        oferta = services.ofertar(solicitud_id, por=request.user, **entrada.validated_data)
        return Response(MiOfertaSalida(oferta).data, status=status.HTTP_201_CREATED)

    def _exigir(self, request, permiso) -> None:
        """Leer es del cliente y enviar es del técnico: se comprueba por método."""
        if not permiso().has_permission(request, self):
            self.permission_denied(request)


class MisOfertasView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="ofertas_mias", tags=RADAR, responses={200: MiOfertaSalida(many=True)}
    )
    def get(self, request):
        """Mis ofertas que siguen en una subasta, de la más reciente a la más antigua."""
        tecnico = tecnicos.tecnico_de(request.user)
        return Response(MiOfertaSalida(selectors.ofertas_enviadas_por(tecnico), many=True).data)


@extend_schema_view(
    post=extend_schema(
        operation_id="ofertas_confirmar",
        tags=RADAR,
        request=None,
        responses={200: MiOfertaSalida, 404: ErrorSalida, 409: ErrorSalida},
    )
)
class ConfirmarOfertaView(APIView):
    """El cliente actualizó su solicitud y yo mantengo mi precio: mi oferta vuelve a valer."""

    permission_classes = [EsTecnico]

    def post(self, request, oferta_id):
        return Response(MiOfertaSalida(services.confirmar(oferta_id, por=request.user)).data)


@extend_schema_view(
    post=extend_schema(
        operation_id="ofertas_elegir",
        tags=CLIENTE,
        request=None,
        responses={200: OfertaSalida, 404: ErrorSalida, 409: ErrorSalida},
    )
)
class ElegirOfertaView(APIView):
    """Elijo esta oferta. La solicitud queda `asignada` y nace mi código de llegada.

    Desde aquí el técnico ve mi dirección y mi teléfono, y yo el suyo. Las demás ofertas
    quedan `descartada`. Una oferta `desactualizada` responde 409 `oferta_desactualizada`.
    """

    permission_classes = [EsCliente]

    def post(self, request, oferta_id):
        return Response(OfertaSalida(services.elegir(oferta_id, por=request.user)).data)


class AmpliacionesView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="ampliaciones_pedir",
        tags=TRABAJOS,
        request=AmpliacionEntrada,
        responses={
            201: AmpliacionSalida,
            404: ErrorSalida,
            409: ErrorSalida,
            422: ErrorSalida,
        },
    )
    def post(self, request, solicitud_id):
        """Encontré algo más y pido ampliar el presupuesto. Solo mientras estoy `en_trabajo`.

        No puedo terminar el trabajo hasta que el cliente responda.
        """
        entrada = AmpliacionEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        ampliacion = services.pedir_ampliacion(
            solicitud_id, por=request.user, **entrada.validated_data
        )
        return Response(AmpliacionSalida(ampliacion).data, status=status.HTTP_201_CREATED)


class RespuestaDeAmpliacionView(APIView):
    permission_classes = [EsCliente]

    @extend_schema(
        operation_id="ampliaciones_responder",
        tags=CLIENTE,
        request=RespuestaDeAmpliacionEntrada,
        responses={200: AmpliacionSalida, 404: ErrorSalida, 409: ErrorSalida},
    )
    def post(self, request, ampliacion_id):
        """Apruebo o rechazo la ampliación. Si la apruebo, su monto se suma al total."""
        entrada = RespuestaDeAmpliacionEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        ampliacion = services.responder_ampliacion(
            ampliacion_id, por=request.user, **entrada.validated_data
        )
        return Response(AmpliacionSalida(ampliacion).data)
