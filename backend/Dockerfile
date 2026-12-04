# ---------------------------------------------------------------------------
# Imagem do backend. O contexto do build e a RAIZ do projeto (no compose e no
# Render), porque a imagem tambem leva o site pronto: assim o Render roda o
# site e a API em um servico so, com um link so e sem problema de CORS.
# ---------------------------------------------------------------------------

# Etapa 1: gera os arquivos estaticos do front-end (pasta dist/).
FROM node:20-alpine AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Etapa 2: Python com a API. O Node fica para tras, so o dist/ vem junto.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/*.py ./
COPY --from=front /front/dist ./site

RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

# O Render escolhe a porta e avisa pela variavel PORT; sem ela (compose)
# fica a 5000. Forma "sh -c" para o ${PORT} ser trocado pelo valor.
# 2 workers: o plano gratis do Render tem pouca memoria.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 2 --timeout 60 backend:app"]
