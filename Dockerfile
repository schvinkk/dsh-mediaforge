FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MEDIAFORGE_HOST=0.0.0.0 \
    MEDIAFORGE_ALLOW_LOCAL_CONTAINER_BIND=true \
    MEDIAFORGE_PORT=8765 \
    MEDIAFORGE_DB=/data/mediaforge.sqlite3

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY mediaforge ./mediaforge

RUN python -m pip install --no-cache-dir . \
    && useradd --system --uid 10001 --create-home mediaforge \
    && mkdir -p /data \
    && chown -R mediaforge:mediaforge /data

USER mediaforge

EXPOSE 8765
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=3)" || exit 1

CMD ["mediaforge"]
