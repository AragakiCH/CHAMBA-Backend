"""Endpoints de técnicos. Cada vista valida la entrada, llama a un servicio y responde.

Tres grupos, según quién puede entrar:
- el técnico sobre su propia cuenta (/tecnicos/yo...),
- cualquier usuario con sesión (el perfil público de un técnico),
- Operaciones sobre cualquier técnico.
"""

from django.http import FileResponse
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun import archivos
from apps.comun.api.serializers import ErrorSalida
from apps.comun.permisos import EsOps, EsTecnico
from apps.tecnicos import selectors, services

from .serializers import (
    ESTADOS_DE_TECNICO,
    ConexionEntrada,
    DatosDeTecnicoEntrada,
    DocumentoDeTecnicoEntrada,
    DocumentoDeTecnicoSalida,
    ExamenEntrada,
    FotoDePortafolioEntrada,
    FotoDePortafolioSalida,
    NivelEntrada,
    PerfilPublicoSalida,
    PreguntaDeExamenSalida,
    RegistroDeTecnicoEntrada,
    RevisionDeDocumentoEntrada,
    StrikeEntrada,
    TecnicoOpsSalida,
    TecnicoSalida,
    VisibilidadDeFotoEntrada,
    preguntas_del_examen,
)

TECNICO = ["tecnico"]
OPS = ["operaciones"]


# ====================================================================== el técnico
class RegistroView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="tecnicos_registrar",
        tags=TECNICO,
        request=RegistroDeTecnicoEntrada,
        responses={201: TecnicoSalida, 409: ErrorSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Convierte una cuenta de cliente en técnico y la deja en revisión."""
        entrada = RegistroDeTecnicoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        tecnico = services.registrar(request.user, **entrada.validated_data)
        return Response(TecnicoSalida(tecnico).data, status=status.HTTP_201_CREATED)


class MiCuentaView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(operation_id="tecnicos_yo_ver", tags=TECNICO, responses={200: TecnicoSalida})
    def get(self, request):
        """Mi estado, mis documentos y lo que me falta para ser aprobado."""
        return Response(TecnicoSalida(selectors.tecnico_de(request.user)).data)

    @extend_schema(
        operation_id="tecnicos_yo_actualizar",
        tags=TECNICO,
        request=DatosDeTecnicoEntrada,
        responses={200: TecnicoSalida, 422: ErrorSalida},
    )
    def patch(self, request):
        """Cambia el RUC 10, la cuenta bancaria o los oficios."""
        entrada = DatosDeTecnicoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        tecnico = services.actualizar_datos(
            selectors.tecnico_de(request.user), **entrada.validated_data
        )
        return Response(TecnicoSalida(tecnico).data)


class ConexionView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="tecnicos_yo_conexion",
        tags=TECNICO,
        request=ConexionEntrada,
        responses={200: TecnicoSalida, 409: ErrorSalida},
    )
    def post(self, request):
        """Conectarse para recibir solicitudes, o desconectarse."""
        entrada = ConexionEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.cambiar_conexion(selectors.tecnico_de(request.user), **entrada.validated_data)
        return Response(TecnicoSalida(selectors.tecnico_de(request.user)).data)


class MisDocumentosView(APIView):
    permission_classes = [EsTecnico]
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="tecnicos_yo_documentos_subir",
        tags=TECNICO,
        request={"multipart/form-data": DocumentoDeTecnicoEntrada},
        responses={200: DocumentoDeTecnicoSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Sube el DNI, la selfie o los antecedentes. Reemplaza al anterior del mismo tipo."""
        entrada = DocumentoDeTecnicoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        documento = services.subir_documento(
            selectors.tecnico_de(request.user), **entrada.validated_data
        )
        return Response(DocumentoDeTecnicoSalida(documento).data)


class ExamenView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="tecnicos_examen_ver",
        tags=TECNICO,
        responses={200: PreguntaDeExamenSalida(many=True)},
    )
    def get(self, request):
        """Las preguntas del examen, sin la respuesta correcta."""
        return Response(preguntas_del_examen())

    @extend_schema(
        operation_id="tecnicos_examen_rendir",
        tags=TECNICO,
        request=ExamenEntrada,
        responses={200: DocumentoDeTecnicoSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Envía la posición de la opción elegida en cada pregunta, contando desde 0."""
        entrada = ExamenEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        documento = services.rendir_examen(
            selectors.tecnico_de(request.user), **entrada.validated_data
        )
        return Response(DocumentoDeTecnicoSalida(documento).data)


class MiPortafolioView(APIView):
    permission_classes = [EsTecnico]
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="tecnicos_yo_portafolio_listar",
        tags=TECNICO,
        responses={200: FotoDePortafolioSalida(many=True)},
    )
    def get(self, request):
        fotos = selectors.fotos_de(selectors.tecnico_de(request.user))
        return Response(FotoDePortafolioSalida(fotos, many=True, context={"request": request}).data)

    @extend_schema(
        operation_id="tecnicos_yo_portafolio_agregar",
        tags=TECNICO,
        request={"multipart/form-data": FotoDePortafolioEntrada},
        responses={201: FotoDePortafolioSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Suma una foto de herramientas o de un trabajo terminado."""
        entrada = FotoDePortafolioEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        foto = services.agregar_foto(selectors.tecnico_de(request.user), **entrada.validated_data)
        salida = FotoDePortafolioSalida(foto, context={"request": request})
        return Response(salida.data, status=status.HTTP_201_CREATED)


class MiFotoView(APIView):
    permission_classes = [EsTecnico]

    @extend_schema(
        operation_id="tecnicos_yo_portafolio_visibilidad",
        tags=TECNICO,
        request=VisibilidadDeFotoEntrada,
        responses={200: FotoDePortafolioSalida, 404: ErrorSalida},
    )
    def patch(self, request, foto_id):
        """Muestra u oculta una foto en el perfil público."""
        entrada = VisibilidadDeFotoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        foto = services.cambiar_visibilidad(
            selectors.tecnico_de(request.user), foto_id=foto_id, **entrada.validated_data
        )
        return Response(FotoDePortafolioSalida(foto, context={"request": request}).data)

    @extend_schema(
        operation_id="tecnicos_yo_portafolio_quitar",
        tags=TECNICO,
        responses={204: None, 404: ErrorSalida},
    )
    def delete(self, request, foto_id):
        services.quitar_foto(selectors.tecnico_de(request.user), foto_id=foto_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ====================================================================== cualquier usuario
class PerfilPublicoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="tecnicos_perfil",
        tags=["catalogo"],
        responses={200: PerfilPublicoSalida, 404: ErrorSalida},
    )
    def get(self, request, tecnico_id):
        """Lo que un cliente ve de un técnico activo: nivel, oficios y fotos visibles."""
        tecnico = selectors.perfil_publico(tecnico_id)
        return Response(PerfilPublicoSalida(tecnico, context={"request": request}).data)


class ArchivoDeDocumentoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="tecnicos_documentos_archivo",
        tags=OPS,
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY, 404: ErrorSalida},
    )
    def get(self, request, documento_id):
        """Descarga un documento privado. Solo Operaciones y el técnico dueño."""
        documento = selectors.documento_visible_para(request.user, documento_id)
        return FileResponse(
            documento.archivo.open("rb"),
            content_type=archivos.tipo_de_contenido(documento.archivo.name),
        )


# ====================================================================== Operaciones
class TecnicosView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="ops_tecnicos_listar",
        tags=OPS,
        parameters=[OpenApiParameter("estado", str, enum=ESTADOS_DE_TECNICO, required=False)],
        responses={200: TecnicoOpsSalida(many=True)},
    )
    def get(self, request):
        """Todos los técnicos. Con ?estado=revision, los que esperan aprobación."""
        estado = request.query_params.get("estado")
        if estado and estado not in ESTADOS_DE_TECNICO:
            estado = None
        return Response(TecnicoOpsSalida(selectors.tecnicos(estado=estado), many=True).data)


class TecnicoView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="ops_tecnicos_ver",
        tags=OPS,
        responses={200: TecnicoOpsSalida, 404: ErrorSalida},
    )
    def get(self, request, tecnico_id):
        return Response(TecnicoOpsSalida(selectors.tecnico_por_id(tecnico_id)).data)


class _AccionDeOpsView(APIView):
    """Base de las acciones sin datos: aprobar, rechazar, suspender y reactivar."""

    permission_classes = [EsOps]
    servicio = None

    def post(self, request, tecnico_id):
        tecnico = type(self).servicio(tecnico_id, por=request.user)
        return Response(TecnicoOpsSalida(tecnico).data)


def _documentar(operacion: str):
    """Describe en el contrato una acción sin datos: no recibe cuerpo y devuelve al técnico."""
    return extend_schema_view(
        post=extend_schema(
            operation_id=operacion,
            tags=OPS,
            request=None,
            responses={200: TecnicoOpsSalida, 404: ErrorSalida, 409: ErrorSalida},
        )
    )


@_documentar("ops_tecnicos_aprobar")
class AprobarView(_AccionDeOpsView):
    """Activa al técnico en nivel Base.

    Si responde 409 `requisitos_incompletos`, `detalles.faltan` dice qué falta.
    """

    servicio = staticmethod(services.aprobar)


@_documentar("ops_tecnicos_rechazar")
class RechazarView(_AccionDeOpsView):
    servicio = staticmethod(services.rechazar)


@_documentar("ops_tecnicos_suspender")
class SuspenderView(_AccionDeOpsView):
    servicio = staticmethod(services.suspender)


@_documentar("ops_tecnicos_reactivar")
class ReactivarView(_AccionDeOpsView):
    servicio = staticmethod(services.reactivar)


class NivelView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="ops_tecnicos_nivel",
        tags=OPS,
        request=NivelEntrada,
        responses={200: TecnicoOpsSalida, 404: ErrorSalida},
    )
    def post(self, request, tecnico_id):
        """Cambia el nivel: base, pro o elite."""
        entrada = NivelEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        tecnico = services.cambiar_nivel(tecnico_id, por=request.user, **entrada.validated_data)
        return Response(TecnicoOpsSalida(tecnico).data)


class StrikesView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="ops_tecnicos_strike",
        tags=OPS,
        request=StrikeEntrada,
        responses={200: TecnicoOpsSalida, 404: ErrorSalida},
    )
    def post(self, request, tecnico_id):
        """Aplica un strike por fuga. Al tercero, la cuenta queda suspendida."""
        entrada = StrikeEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        tecnico = services.aplicar_strike(tecnico_id, por=request.user, **entrada.validated_data)
        return Response(TecnicoOpsSalida(tecnico).data)


class RevisionDeDocumentoView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="ops_documentos_revisar",
        tags=OPS,
        request=RevisionDeDocumentoEntrada,
        responses={200: DocumentoDeTecnicoSalida, 404: ErrorSalida},
    )
    def post(self, request, documento_id):
        """Aprueba o rechaza un documento. Al aprobar se puede anotar cuándo vence."""
        entrada = RevisionDeDocumentoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        documento = services.revisar_documento(
            documento_id, por=request.user, **entrada.validated_data
        )
        return Response(DocumentoDeTecnicoSalida(documento).data)
