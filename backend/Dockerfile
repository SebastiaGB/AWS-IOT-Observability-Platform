FROM python:3.12-slim AS builder

WORKDIR /build/backend

COPY backend/requirements.lock.txt ./requirements.lock.txt
COPY shared/ /build/shared/

RUN sed '/^-e /d' requirements.lock.txt > constraints.txt \
    && python -m pip wheel --no-cache-dir --wheel-dir /wheels \
       -r constraints.txt -c constraints.txt ../shared

FROM python:3.12-slim

ARG IMAGE_VERSION=0.1.0-dev
LABEL org.opencontainers.image.title="IoT Observability Platform API" \
      org.opencontainers.image.version="${IMAGE_VERSION}" \
      org.opencontainers.image.description="FastAPI backend for IoT Observability Platform"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app/backend

RUN groupadd --gid 10001 backend \
    && useradd --uid 10001 --gid 10001 --no-create-home backend

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl \
    && python -m pip check \
    && rm -rf /wheels

COPY --chown=10001:10001 backend/app/ ./app/
COPY --chown=10001:10001 backend/migrations/ ./migrations/
COPY --chown=10001:10001 backend/alembic.ini ./alembic.ini

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
