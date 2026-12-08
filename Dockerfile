# Mukujo kiosk API — GPU-less image.
#
# Build context is Routing_Map_Prototype/, but the app is copied to /app/Routing_Map_Prototype
# on purpose: kiosk_voice.py resolves its cache dir as parents[2] of the module file, which
# would otherwise land on "/" .

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app/Routing_Map_Prototype

# Dependencies first so editing application code doesn't reinstall them on every build.
COPY requirements-docker.txt ./
RUN pip install --no-cache-dir -r requirements-docker.txt

COPY . .

# Warm the pythainlp newmm dictionary at build time. The first tokenize() otherwise pays the
# corpus load inside the first visitor's request, which is exactly the latency the kiosk is
# being measured on.
RUN python -c "from pythainlp.tokenize import word_tokenize; word_tokenize('ห้องน้ำอยู่ชั้นไหน')"

# Not root: the API serves uploads (audio) and writes a TTS cache.
RUN useradd --create-home --uid 10001 kiosk \
    && mkdir -p /app/tmp \
    && chown -R kiosk:kiosk /app
USER kiosk

EXPOSE 8765

# Defaults describe the GPU-less deployment this image exists for; docker-compose.yml
# overrides whichever of these the operator wants pointed somewhere else.
ENV MUKUJO_KIOSK_LLM_PROVIDER=openrouter \
    MUKUJO_KIOSK_STT_PROVIDER=openrouter \
    MUKUJO_KIOSK_USE_OLLAMA=1 \
    MUKUJO_KIOSK_USE_STT=1

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "scripts.grand_quartier_kiosk_api:app", "--host", "0.0.0.0", "--port", "8765"]
