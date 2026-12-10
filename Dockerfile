# VidKeep - single container: web UI + API + download workers.
# Deno is required by yt-dlp for full YouTube support (JS challenge solving, yt-dlp >= 2025.11.12).
FROM python:3.13-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/data \
    PLATFORM_STATUS_FILE=/data/platform_status.json \
    DENO_DIR=/data/.deno \
    XDG_CACHE_HOME=/data/.cache

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates tini curl unzip \
 && rm -rf /var/lib/apt/lists/*
# Deno: official release binary (fallback: the PyPI build). Pinned by DENO_VERSION if set.
ARG DENO_VERSION=latest
RUN set -e; arch="$(uname -m)"; \
    case "$arch" in x86_64) t=x86_64-unknown-linux-gnu ;; aarch64) t=aarch64-unknown-linux-gnu ;; *) t= ;; esac; \
    if [ "$DENO_VERSION" = latest ]; then base=https://github.com/denoland/deno/releases/latest/download; \
    else base=https://github.com/denoland/deno/releases/download/v$DENO_VERSION; fi; \
    if [ -n "$t" ] && curl -fsSL "$base/deno-$t.zip" -o /tmp/deno.zip; then \
      unzip -q /tmp/deno.zip -d /usr/local/bin && chmod 755 /usr/local/bin/deno && rm /tmp/deno.zip; \
    else pip install deno && ln -sf "$(python -c 'import shutil;print(shutil.which("deno"))')" /usr/local/bin/deno || true; fi; \
    /usr/local/bin/deno --version

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY data ./data

RUN useradd --system --uid 10001 --create-home vidkeep \
 && mkdir -p /data && chown vidkeep:vidkeep /data
USER vidkeep

# Build-time self check: every required tool is present and importable.
RUN python -c "import yt_dlp, yt_dlp_ejs, curl_cffi, starlette, uvicorn; print('yt-dlp', yt_dlp.version.__version__)" \
 && ffmpeg -version | head -1 && ffprobe -version | head -1 && deno --version | head -1

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=8s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+__import__('os').environ.get('PORT','8000')+'/api/health',timeout=6).status==200 else 1)"

# One process on purpose: job state lives in memory and workers are threads (MAX_WORKERS).
ENTRYPOINT ["tini", "--"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 30"]
