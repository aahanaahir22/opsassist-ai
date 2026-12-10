FROM python:3.12-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace/apps/api

RUN apt-get update \
    && apt-get install --only-upgrade --no-install-recommends -y \
        libc-bin libc6 libssl3t64 libzstd1 openssl openssl-provider-legacy \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api /workspace/apps/api
# The service runs with Uvicorn. Remove pip and its vendored build tools after installation.
RUN python -m pip install --upgrade pip \
    && python -m pip install /workspace/apps/api \
    && python -m pip uninstall -y pip

COPY data /workspace/data
ENV PYTHONPATH=/workspace/apps/api OPSASSIST_DATA_DIR=/workspace/data OPSASSIST_AUTO_CREATE_SCHEMA=false
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
