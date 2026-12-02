FROM python:3.12-slim

# Logs do Python aparecem na hora no painel do Render
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Roda sem privilégios de root
RUN useradd --create-home appuser
USER appuser

# O Render informa a porta na variável PORT; localmente usa 8000.
# Gunicorn com 2 processos x 4 threads (plano gratuito tem 512 MB de RAM).
CMD gunicorn backend:app \
    --bind 0.0.0.0:${PORT:-8000} \
    --workers ${WEB_CONCURRENCY:-2} \
    --threads 4 \
    --timeout 60 \
    --access-logfile -
