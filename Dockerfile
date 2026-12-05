FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd --create-home dermaai && chown -R dermaai /app
USER dermaai
EXPOSE 8000 8501
CMD ["uvicorn", "dermaai.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
