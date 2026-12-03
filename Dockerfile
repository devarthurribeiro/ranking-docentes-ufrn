FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RANKING_DATA_DIR=/app/data \
    RANKING_DB_PATH=/app/data/gold/ranking_docentes_ufrn.db \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates openssl \
    && curl -fsSL http://secure.globalsign.com/cacert/rnpicpedugr46ovtlsca2025.crt -o /tmp/rnp.der \
    && openssl x509 -inform DER -in /tmp/rnp.der -out /usr/local/share/ca-certificates/rnp-icpedu-2025.crt \
    && rm -f /tmp/rnp.der \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir \
      "fastapi>=0.115.0" \
      "uvicorn[standard]>=0.32.0" \
      "pydantic>=2.7.0" \
      "duckdb>=1.1.0" \
      "polars>=1.12.0" \
      "pandas>=2.2.0" \
      "httpx>=0.27.0" \
      "beautifulsoup4>=4.12.0" \
      "lxml>=5.3.0" \
      "scipy>=1.14.0" \
      "numpy>=2.0.0" \
      "pyarrow>=18.0.0" \
      "truststore>=0.10.0"

COPY backend/ /app/backend/
COPY etl/ /app/etl/
COPY db/ /app/db/
COPY scripts/docker-entrypoint.sh /app/scripts/docker-entrypoint.sh
COPY data/gold/ranking_docentes_ufrn.db.gz /app/seed/ranking_docentes_ufrn.db.gz

RUN chmod +x /app/scripts/docker-entrypoint.sh \
    && mkdir -p /app/data/gold /app/data/bronze /app/data/silver

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1

ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
