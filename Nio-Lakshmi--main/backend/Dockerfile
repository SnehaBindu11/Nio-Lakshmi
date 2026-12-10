# Nio Lakshmi backend. Single worker only: sessions and rate limits are in memory.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf-cache
WORKDIR /app/backend

# Dependencies first (cached layer). requirements.txt pins everything, including the CPU-only torch wheel.
COPY backend/requirements.txt ./requirements.txt
# Optional: behind a TLS-inspecting proxy, build with  --secret id=cabundle,src=/path/to/ca-bundle.crt  (not needed otherwise).
RUN --mount=type=secret,id=cabundle,required=false \
    if [ -f /run/secrets/cabundle ]; then export PIP_CERT=/run/secrets/cabundle SSL_CERT_FILE=/run/secrets/cabundle REQUESTS_CA_BUNDLE=/run/secrets/cabundle; fi; \
    pip install -r requirements.txt

# Embedding model baked into the image so the container never downloads at start-up.
RUN --mount=type=secret,id=cabundle,required=false \
    if [ -f /run/secrets/cabundle ]; then export SSL_CERT_FILE=/run/secrets/cabundle REQUESTS_CA_BUNDLE=/run/secrets/cabundle CURL_CA_BUNDLE=/run/secrets/cabundle; fi; \
    python -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/all-MiniLM-L6-v2')"

COPY backend/app ./app
COPY scripts /app/scripts

# Runtime data is NOT in the image: mount the FAQ file and a writable index directory.
#   /data/FAQ.xlsx  (read-only)   /data/index  (chroma_db, bm25_index.json, faq_snapshot.json)
ENV ENVIRONMENT=production \
    FAQ_FILE_PATH=/data/FAQ.xlsx \
    FAQ_SNAPSHOT_PATH=/data/index/faq_snapshot.json \
    CHROMA_PERSIST_DIRECTORY=/data/index/chroma_db \
    BM25_INDEX_PATH=/data/index/bm25_index.json

RUN useradd --system --uid 10001 nio && mkdir -p /data/index && chown -R nio /data/index /opt/hf-cache
USER nio
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request,json,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4)).get('ready') else 1)"
# --proxy-headers is deliberately NOT set: see README (rate limiting behind a load balancer).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
