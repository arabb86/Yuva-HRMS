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
# Forwarded client IPs are trusted only from the addresses in FORWARDED_ALLOW_IPS
# (your load balancer). Never set it to "*" unless the API is unreachable except
# through that proxy, or anyone can fake their IP address.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
