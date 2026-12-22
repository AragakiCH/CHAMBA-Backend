from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.solicitudes import selectors

from .serializers import CategoriaSalida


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
