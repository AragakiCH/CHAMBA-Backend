"""Consultas de lectura de solicitudes."""

from collections.abc import Iterable

from django.db.models import QuerySet

from .models import Categoria


def categorias() -> QuerySet[Categoria]:
    return Categoria.objects.all()


def categorias_por_slug(slugs: Iterable[str]) -> list[Categoria]:
    """Las categorías con esos slugs. Si falta alguna, la lista sale más corta."""
    return list(Categoria.objects.filter(slug__in=set(slugs)))
