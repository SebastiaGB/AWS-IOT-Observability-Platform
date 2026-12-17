FROM python:3.12-slim AS builder
WORKDIR /build/simulator
COPY shared/ /build/shared/
COPY simulator/requirements.lock.txt ./requirements.lock.txt
RUN sed '/^-e /d' requirements.lock.txt > constraints.txt \
    && python -m pip wheel --no-cache-dir --wheel-dir /wheels \
       -r constraints.txt -c constraints.txt ../shared

FROM python:3.12-slim
ARG IMAGE_VERSION=0.1.0-dev
LABEL org.opencontainers.image.title="IoT Observability Platform Simulator" \
      org.opencontainers.image.version="${IMAGE_VERSION}" \
      org.opencontainers.image.description="IoT metrics and incident simulation engine"
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src
WORKDIR /app
RUN groupadd --gid 10001 simulator \
    && useradd --uid 10001 --gid 10001 --no-create-home simulator
COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl \
    && python -m pip check \
    && rm -rf /wheels
COPY simulator/src/ /app/src/
USER 10001:10001
CMD ["python", "-m", "iot_simulator.main"]
