ARG BASE=python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
FROM ${BASE} AS build
WORKDIR /app/backend
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.13.0 && \
    uv sync --locked --no-dev --no-install-project --no-cache --no-python-downloads

FROM ${BASE}
WORKDIR /app/backend
ENV PATH="/app/backend/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
COPY --from=build /app/backend/.venv .venv
COPY procureai ./procureai
COPY migrations ./migrations
COPY alembic.ini .
COPY tests/fixtures/synthetic ./tests/fixtures/synthetic
RUN mkdir -p /app/secrets && chown 10001:10001 /app/secrets && chmod 700 /app/secrets
USER 10001:10001
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready',timeout=4)"]
CMD ["uvicorn","procureai.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers","--timeout-graceful-shutdown","30","--timeout-keep-alive","5","--limit-concurrency","64"]
