# ==============================================================================
# NEXORA AI — Single-Container Production Dockerfile
# Target: Hugging Face Docker Spaces (free CPU, port 7860, non-root UID 1000)
#   Also works locally: docker build -t nexora-ai .
#                       docker run --rm -p 7860:7860 -e JWT_SECRET_KEY=... nexora-ai
# ==============================================================================

# ---------- Stage 1: Build React + Vite Frontend ----------
FROM node:22-alpine AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: FastAPI Backend + Static SPA ----------
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    DEBUG=false \
    PORT=7860 \
    FRONTEND_DIST_DIR=/app/static \
    DATABASE_URL=sqlite:////app/backend/data/nexora.db \
    DOCUMENTS_DIR=/app/backend/data/documents \
    CORS_ORIGINS=http://127.0.0.1:7860,http://localhost:7860

# Hugging Face Spaces runs containers as UID 1000
RUN useradd -m -u 1000 user

WORKDIR /app/backend

# Install pinned Python dependencies first for better layer caching
COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy backend source & dataset (NO .env, NO .db, NO prebuilt .joblib)
COPY backend/app ./app
COPY backend/pytest.ini ./pytest.ini

# Train the ML classifier cleanly inside the image build (zero committed pickles)
RUN python -m app.ml.train

# Copy compiled React frontend bundle into /app/static
COPY --from=frontend-builder /build/frontend/dist /app/static

# Prepare writable data directories owned by non-root user
RUN mkdir -p /app/backend/data/documents && chown -R user:user /app

USER user
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/v1/health', timeout=4)" || exit 1

# IMPORTANT: Run strictly with --workers 1 so in-memory DSARegistry and auth
# rate limiters stay consistent within a single process.
# JWT_SECRET_KEY (>= 32 chars) MUST be injected via runtime environment / HF Space Secrets.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
