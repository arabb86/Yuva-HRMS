FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data/files && chown appuser:appuser /data/files
ENV FILE_STORAGE_DIR=/data/files
USER appuser

EXPOSE 8000
# The app works out the real client address itself (attendance depends on it), trusting
# X-Forwarded-For only from TRUSTED_PROXIES. Uvicorn's own header handling is switched
# off so there is exactly one place that decides.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
