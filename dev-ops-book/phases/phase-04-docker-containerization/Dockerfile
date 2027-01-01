FROM python:3.13.5-slim-bookworm AS build

WORKDIR /build
COPY app/service.py ./service.py
RUN python -m compileall -q -b -f service.py

FROM python:3.13.5-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=build --chown=65532:65532 /build/service.pyc /app/service.pyc
USER 65532:65532
ENTRYPOINT ["python3", "-I", "/app/service.pyc"]
