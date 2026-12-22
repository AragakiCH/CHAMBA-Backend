"""Endpoints de precios: el cotizador y la edición de parámetros."""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun.api.serializers import ErrorSalida
from apps.comun.errores import ReglaIncumplida
from apps.comun.permisos import EsOps, solo_roles
from apps.comun.roles import Rol
from apps.precios import selectors, services
from apps.precios.dominio import Modo, Nivel, cotizar
from apps.precios.dominio.claves import CLAVES
from apps.tecnicos import selectors as tecnicos

from .serializers import (
    CotizacionSalida,
    CotizarEntrada,
    EditarParametrosEntrada,
    ParametrosSalida,
)


class CotizarView(APIView):
    permission_classes = [solo_roles(Rol.TECNICO, Rol.OPS)]

    @extend_schema(
        operation_id="precios_cotizar",
        tags=["precios"],
        request=CotizarEntrada,
        responses={200: CotizacionSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Cuánto verá el cliente si el técnico ofrece ese neto. La app nunca calcula precios."""
        entrada = CotizarEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        if request.user.rol == Rol.TECNICO:
            nivel = tecnicos.nivel_de(request.user)
        elif "nivel" in datos:
            nivel = Nivel(datos["nivel"])
        else:
            raise ReglaIncumplida("Indica el nivel del técnico para cotizar.")

        modo = Modo(datos["modo"])
        parametros = selectors.parametros_vigentes()
        cotizacion = cotizar(datos["neto"], nivel, modo, parametros)
        return Response(
            CotizacionSalida(
                {
                    "neto": cotizacion.neto,
                    "tarifa": cotizacion.tarifa,
                    "fiscal": cotizacion.fiscal,
                    "igv": cotizacion.igv,
                    "total": cotizacion.total,
                    "detraccion": cotizacion.detraccion,
                    "markup": cotizacion.markup,
                    "nivel": nivel.value,
                    "modo": modo.value,
                    "parametros_version": parametros.version,
                }
            ).data
        )


class ParametrosView(APIView):
    permission_classes = [EsOps]

    @extend_schema(
        operation_id="precios_parametros_ver",
        tags=["operaciones"],
        responses={200: ParametrosSalida},
    )
    def get(self, request):
        """Los parámetros vigentes del motor de precios."""
        return Response(_salida(selectors.version_vigente()))

    @extend_schema(
        operation_id="precios_parametros_editar",
        tags=["operaciones"],
        request=EditarParametrosEntrada,
        responses={200: ParametrosSalida, 409: ErrorSalida, 422: ErrorSalida},
    )
    def post(self, request):
        """Crea una versión nueva con los valores que cambian. Lo ya cotizado no se altera."""
        entrada = EditarParametrosEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        parametros = services.editar_parametros(
            cambios=entrada.validated_data["cambios"],
            vigente_desde=entrada.validated_data.get("vigente_desde"),
            editado_por=request.user,
        )
        return Response(_salida(parametros.version))


def _salida(version: int) -> dict:
    valores = selectors.valores_de(version)
    return ParametrosSalida(
        {
            "version": version,
            "parametros": [
                {
                    "nombre": clave.nombre,
                    "tipo": clave.tipo,
                    "descripcion": clave.descripcion,
                    "valor": valores[clave.nombre],
                }
                for clave in CLAVES.values()
            ],
        }
    ).data
