# Imagen de desarrollo. web, worker y beat usan esta misma imagen con distinto comando.
# La imagen de producción (sin herramientas de desarrollo) se arma con el despliegue.
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# GeoDjango necesita GDAL, GEOS y PROJ para hablar con PostGIS.
RUN apt-get update \
    && apt-get install -y --no-install-recommends binutils libproj-dev gdal-bin \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

WORKDIR /app

# Primero las dependencias: esta capa solo se reconstruye si cambian.
# El entorno virtual vive en /opt/venv, fuera de /app, para que el volumen de
# desarrollo no lo tape.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen

COPY . .

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
