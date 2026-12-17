FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=10000

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    fonts-dejavu-core \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN addgroup --system appuser && adduser --system --ingroup appuser appuser

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . /app

RUN sed -i 's/\r$//' /app/docker-entrypoint.sh \
    && chmod +x /app/docker-entrypoint.sh \
    && mkdir -p /app/staticfiles /app/media

RUN DJANGO_DEBUG=False \
    DJANGO_SECRET_KEY="build-only-placeholder-key-replaced-at-runtime-000000000000000" \
    DJANGO_ALLOWED_HOSTS="localhost" \
    python manage.py collectstatic --noinput

RUN chown -R appuser:appuser /app/media /app/staticfiles

USER appuser

EXPOSE 10000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
