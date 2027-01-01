FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/appuser/.cache/huggingface

WORKDIR /app

COPY backend/requirements.txt backend/requirements-embeddings.txt backend/requirements-voice.txt ./

ARG INSTALL_EMBEDDINGS=false
ARG INSTALL_VOICE=true
# espeak-ng: light local TTS engine (French + Arabic voices).
RUN if [ "$INSTALL_VOICE" = "true" ]; then \
         apt-get update \
         && apt-get install -y --no-install-recommends espeak-ng \
         && rm -rf /var/lib/apt/lists/*; \
       fi
RUN if [ "$INSTALL_EMBEDDINGS" = "true" ]; then pip install --index-url https://download.pytorch.org/whl/cpu torch; fi \
    && pip install --no-cache-dir -r requirements.txt \
    && if [ "$INSTALL_EMBEDDINGS" = "true" ]; then \
         pip install --no-cache-dir -r requirements-embeddings.txt; \
       fi \
    && if [ "$INSTALL_VOICE" = "true" ]; then \
         pip install --no-cache-dir -r requirements-voice.txt; \
       fi

COPY backend/app ./app
COPY scripts ./scripts

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /home/appuser/.cache/huggingface/hub \
    && chown -R appuser:appuser /app /home/appuser/.cache
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
