from django.conf import settings
from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import SaludSalida


class SaludView(APIView):
    """Dice si el servicio está vivo y si llega a la base de datos."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(
        operation_id="salud",
        tags=["sistema"],
        responses={200: SaludSalida, 503: SaludSalida},
    )
    def get(self, request):
        base_de_datos = _base_de_datos_responde()
        cuerpo = {
            "estado": "ok" if base_de_datos else "degradado",
            "base_de_datos": base_de_datos,
            "version": settings.SPECTACULAR_SETTINGS["VERSION"],
        }
        codigo = status.HTTP_200_OK if base_de_datos else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(SaludSalida(cuerpo).data, status=codigo)


def _base_de_datos_responde() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return False
    return True
