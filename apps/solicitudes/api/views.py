"""Endpoints de solicitudes. Cada vista valida la entrada, llama a un servicio y responde.

Tres grupos:
- el cliente: pedir, ver, actualizar, cancelar y confirmar su solicitud;
- el técnico antes del match: el radar con lo que puede cotizar;
- el técnico asignado: sus trabajos y las acciones del servicio en curso.
"""

from django.http import FileResponse
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun import archivos
from apps.comun.api.serializers import ErrorSalida
from apps.comun.permisos import EsCliente, EsTecnico, solo_roles
from apps.comun.roles import Rol
from apps.ofertas import selectors as ofertas
from apps.solicitudes import selectors, services
from apps.tecnicos import selectors as tecnicos

from .serializers import (
    ESTADOS_DE_SOLICITUD,
    ActualizarSolicitudEntrada,
    CancelarEntrada,
    CategoriaSalida,
    CodigoDeLlegadaEntrada,
    EstadoDeSolicitudSalida,
    FotoDeSolicitudSalida,
    FotoDeTrabajoEntrada,
    LlegadaEntrada,
    SolicitudEnRadarSalida,
    SolicitudEntrada,
    SolicitudSalida,
    TrabajoSalida,
)

CLIENTE = ["cliente: solicitudes"]
RADAR = ["tecnico: radar"]
TRABAJOS = ["tecnico: trabajos"]

_FILTRO_POR_ESTADO = OpenApiParameter(
    "estado", str, enum=ESTADOS_DE_SOLICITUD, description="Solo las que están en ese estado."
)


def _estado_pedido(request) -> str | None:
    """El filtro ?estado= si es un estado que existe; cualquier otra cosa se ignora."""
    estado = request.query_params.get("estado")
    return estado if estado in ESTADOS_DE_SOLICITUD else None


class CategoriasView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        operation_id="categorias_listar",
        tags=["catalogo"],
        responses={200: CategoriaSalida(many=True)},
    )
    def get(self, request):
        """Los oficios que se pueden pedir, con el asistente de cada uno."""
        return Response(CategoriaSalida(selectors.categorias(), many=True).data)


# ====================================================================== el cliente
class SolicitudesView(APIView):
    permission_classes = [EsCliente]
    # Con fotos el envío es multipart; sin fotos también se acepta JSON.
    parser_classes = [MultiPartParser, JSONParser]

    @extend_schema(
        operation_id="solicitudes_listar",
        tags=CLIENTE,
        parameters=[_FILTRO_POR_ESTADO],
        responses={200: SolicitudSalida(many=True)},
    )
    def get(self, request):
        """Mis solicitudes, de la más reciente a la más antigua."""
        solicitudes = selectors.de_cliente(request.user, estado=_estado_pedido(request))
        return Response(_como_cliente(request, solicitudes, many=True))

    @extend_schema(
        operation_id="solicitudes_crear",
        tags=CLIENTE,
        request={"multipart/form-data": SolicitudEntrada},
        responses={201: SolicitudSalida, 404: ErrorSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Publica una solicitud. Necesitas nombre y DNI en tu perfil, y una dirección guardada."""
        entrada = SolicitudEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        solicitud = services.crear(request.user, **entrada.validated_data)
        return Response(_como_cliente(request, solicitud), status=status.HTTP_201_CREATED)


class SolicitudView(APIView):
    permission_classes = [EsCliente]
    parser_classes = [MultiPartParser, JSONParser]

    @extend_schema(
        operation_id="solicitudes_ver",
        tags=CLIENTE,
        responses={200: SolicitudSalida, 404: ErrorSalida},
    )
    def get(self, request, solicitud_id):
        """Una de mis solicitudes. Desde `asignada` trae al técnico y el código de llegada."""
        solicitud = selectors.solicitud_de_cliente(request.user, solicitud_id)
        return Response(_como_cliente(request, solicitud))

    @extend_schema(
        operation_id="solicitudes_actualizar",
        tags=CLIENTE,
        request={"multipart/form-data": ActualizarSolicitudEntrada},
        responses={200: SolicitudSalida, 404: ErrorSalida, 409: ErrorSalida, 422: ErrorSalida},
    )
    def patch(self, request, solicitud_id):
        """Corrige o completa la solicitud sin cancelarla.

        Sube la versión, y las ofertas que ya tenía quedan `desactualizada` hasta que cada
        técnico confirme la suya. Solo se puede mientras recibe ofertas.
        """
        entrada = ActualizarSolicitudEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        solicitud = services.actualizar(solicitud_id, por=request.user, **entrada.validated_data)
        return Response(_como_cliente(request, solicitud))


class PagoSimuladoView(APIView):
    permission_classes = [EsCliente]

    @extend_schema(
        operation_id="solicitudes_pago_simulado",
        tags=CLIENTE,
        request=None,
        responses={200: SolicitudSalida, 404: ErrorSalida, 409: ErrorSalida},
    )
    def post(self, request, solicitud_id):
        """Solo en desarrollo: da la conformidad sin cobrar y deja el servicio `confirmado`.

        Fuera de desarrollo responde 409 `pago_requerido`. El pago real con Culqi lo
        reemplaza en la etapa 5.
        """
        solicitud = services.confirmar_con_pago_simulado(solicitud_id, por=request.user)
        return Response(_como_cliente(request, solicitud))


class CancelarView(APIView):
    permission_classes = [solo_roles(Rol.CLIENTE, Rol.TECNICO, Rol.OPS)]

    @extend_schema(
        operation_id="solicitudes_cancelar",
        tags=["solicitudes"],
        request=CancelarEntrada,
        responses={
            200: EstadoDeSolicitudSalida,
            403: ErrorSalida,
            404: ErrorSalida,
            409: ErrorSalida,
        },
    )
    def post(self, request, solicitud_id):
        """Cancela una solicitud que aún no termina: su cliente, su técnico u Operaciones.

        El técnico solo puede después del match. Cancelar después del match queda anotado.
        """
        entrada = CancelarEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        solicitud = services.cancelar(solicitud_id, por=request.user, **entrada.validated_data)
        return Response(EstadoDeSolicitudSalida(solicitud).data)


# ====================================================================== el técnico: radar
class RadarView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="radar_listar", tags=RADAR, responses={200: SolicitudEnRadarSalida(many=True)}
    )
    def get(self, request):
        """Las solicitudes que puedo cotizar: abiertas, de mis oficios y en mi distrito.

        No traen dirección ni teléfono: eso se ve cuando el cliente me elige.
        """
        tecnico = tecnicos.tecnico_activo_de(request.user)
        solicitudes = selectors.radar_de(tecnico)
        return Response(_como_radar(request, tecnico, solicitudes, many=True))


class SolicitudDelRadarView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="radar_ver",
        tags=RADAR,
        responses={200: SolicitudEnRadarSalida, 404: ErrorSalida},
    )
    def get(self, request, solicitud_id):
        """Una solicitud de mi radar, con mi oferta si ya envié una."""
        tecnico = tecnicos.tecnico_activo_de(request.user)
        solicitud = selectors.solicitud_del_radar(tecnico, solicitud_id)
        return Response(_como_radar(request, tecnico, solicitud))


# ====================================================================== el técnico: trabajos
class TrabajosView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="trabajos_listar",
        tags=TRABAJOS,
        parameters=[_FILTRO_POR_ESTADO],
        responses={200: TrabajoSalida(many=True)},
    )
    def get(self, request):
        """Las solicitudes que me asignaron, en curso o ya cerradas."""
        tecnico = tecnicos.tecnico_de(request.user)
        trabajos = selectors.trabajos_de(tecnico, estado=_estado_pedido(request))
        return Response(_como_trabajo(request, trabajos, many=True))


class TrabajoView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="trabajos_ver", tags=TRABAJOS, responses={200: TrabajoSalida, 404: ErrorSalida}
    )
    def get(self, request, solicitud_id):
        """Un trabajo mío, con la dirección y el teléfono del cliente."""
        tecnico = tecnicos.tecnico_de(request.user)
        return Response(_como_trabajo(request, selectors.trabajo_de(tecnico, solicitud_id)))


_RESPUESTAS_DE_ACCION = {
    200: TrabajoSalida,
    403: ErrorSalida,
    404: ErrorSalida,
    409: ErrorSalida,
    422: ErrorSalida,
}


@extend_schema_view(
    post=extend_schema(
        operation_id="trabajos_salir",
        tags=TRABAJOS,
        request=None,
        responses=_RESPUESTAS_DE_ACCION,
    )
)
class SalirView(APIView):
    """Aviso que voy en camino. La solicitud pasa de `asignada` a `en_camino`."""

    permission_classes = [EsTecnico]

    def post(self, request, solicitud_id):
        return Response(_como_trabajo(request, services.salir(solicitud_id, por=request.user)))


class LlegarView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="trabajos_llegar",
        tags=TRABAJOS,
        request=LlegadaEntrada,
        responses=_RESPUESTAS_DE_ACCION,
    )
    def post(self, request, solicitud_id):
        """Marco que llegué, con la posición de mi GPS.

        Si no estoy cerca del domicilio responde 422 `fuera_del_domicilio`.
        """
        entrada = LlegadaEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        solicitud = services.llegar(solicitud_id, por=request.user, **entrada.validated_data)
        return Response(_como_trabajo(request, solicitud))


class IniciarView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="trabajos_iniciar",
        tags=TRABAJOS,
        request=CodigoDeLlegadaEntrada,
        responses=_RESPUESTAS_DE_ACCION,
    )
    def post(self, request, solicitud_id):
        """Escribo el código que me dicta el cliente y empiezo a trabajar.

        Código errado: 422 `codigo_incorrecto`, con los intentos que quedan. Al quinto
        fallo se bloquea: 409 `codigo_bloqueado`.
        """
        entrada = CodigoDeLlegadaEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        solicitud = services.iniciar(solicitud_id, por=request.user, **entrada.validated_data)
        return Response(_como_trabajo(request, solicitud))


class FotosDeTrabajoView(APIView):
    permission_classes = [EsTecnico]
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="trabajos_subir_foto",
        tags=TRABAJOS,
        request={"multipart/form-data": FotoDeTrabajoEntrada},
        responses={
            201: FotoDeSolicitudSalida,
            404: ErrorSalida,
            409: ErrorSalida,
            422: ErrorSalida,
        },
    )
    def post(self, request, solicitud_id):
        """Subo la foto del antes o la del después. Sin la del después no puedo terminar."""
        entrada = FotoDeTrabajoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        foto = services.agregar_foto(solicitud_id, por=request.user, **entrada.validated_data)
        salida = FotoDeSolicitudSalida(foto, context={"request": request})
        return Response(salida.data, status=status.HTTP_201_CREATED)


@extend_schema_view(
    post=extend_schema(
        operation_id="trabajos_terminar",
        tags=TRABAJOS,
        request=None,
        responses=_RESPUESTAS_DE_ACCION,
    )
)
class TerminarView(APIView):
    """Cierro el trabajo. Pide la foto del después y que no haya una ampliación sin responder."""

    permission_classes = [EsTecnico]

    def post(self, request, solicitud_id):
        return Response(_como_trabajo(request, services.terminar(solicitud_id, por=request.user)))


# ====================================================================== fotos
class ArchivoDeFotoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="solicitudes_foto_archivo",
        tags=["solicitudes"],
        responses={(200, "image/*"): OpenApiTypes.BINARY, 404: ErrorSalida},
    )
    def get(self, request, foto_id):
        """Descarga una foto de una solicitud. Cada quien ve solo las que le corresponden.

        El cliente dueño y Operaciones ven todas. Un técnico que puede cotizar ve las del
        problema. El técnico asignado ve todas mientras el servicio sigue en curso.
        """
        foto = selectors.foto_visible_para(request.user, foto_id)
        return FileResponse(
            foto.archivo.open("rb"), content_type=archivos.tipo_de_contenido(foto.archivo.name)
        )


# ====================================================================== ayudas
def _como_cliente(request, solicitudes, *, many: bool = False):
    return SolicitudSalida(solicitudes, many=many, context={"request": request}).data


def _como_trabajo(request, solicitudes, *, many: bool = False):
    return TrabajoSalida(solicitudes, many=many, context={"request": request}).data


def _como_radar(request, tecnico, solicitudes, *, many: bool = False):
    lista = solicitudes if many else [solicitudes]
    mis_ofertas = ofertas.ofertas_activas_de(tecnico, [solicitud.id for solicitud in lista])
    contexto = {"request": request, "mis_ofertas": mis_ofertas}
    return SolicitudEnRadarSalida(solicitudes, many=many, context=contexto).data
