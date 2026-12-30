FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY apps/web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 INSPECTRA_HOME=/var/lib/inspectra OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
RUN useradd -r -u 10001 -d /app inspectra && mkdir -p /var/lib/inspectra && chown inspectra /var/lib/inspectra
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY ml ./ml
COPY services ./services
COPY --from=ui /ui/dist ./apps/web/dist
USER inspectra
EXPOSE 8000
HEALTHCHECK --interval=12s --timeout=6s --start-period=18s --retries=4 CMD python -c "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/ready',timeout=5)"
CMD ["python","-m","uvicorn","services.api.main:app","--host","0.0.0.0","--port","8000"]
