FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --retries 10 --timeout 60 "pip>=26.2,<27" "setuptools>=78.1.1" && \
    python -m pip install --retries 10 --resume-retries 10 --timeout 60 -r requirements.txt && \
    python -m pip uninstall -y pip
ENV PIP_NO_CACHE_DIR=1
COPY dermaai/ dermaai/
COPY alembic/ alembic/
COPY alembic.ini .
COPY .streamlit/config.toml .streamlit/config.toml
# Karantinadaki eski veri (data/legacy) ve ondan türetilen dosyalar imaja BİLEREK alınmaz (bkz. .dockerignore).
RUN useradd --create-home --uid 10001 dermaai && mkdir -p /app/data/raw /app/data/yonetisim /kilit && chown dermaai /app/data/raw /app/data/yonetisim /kilit
USER dermaai
EXPOSE 8000 8501
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/saglik', timeout=4)" || exit 1
CMD ["uvicorn", "dermaai.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
