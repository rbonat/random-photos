FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
# Bajtkod powstaje przy budowie, bo działający kontener nie ma gdzie go zapisać.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY app ./app
# Obraz ma działać z dowolnym UID, także gdy pliki w repo ma prawo czytać tylko właściciel.
RUN python -m compileall -q app && chmod -R u=rwX,go=rX app

FROM python:3.13-slim
ENV PATH=/srv/.venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /srv
COPY --from=build /srv ./
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
# Jeden proces, bo indeks zdjęć jest w pamięci procesu.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
