"""Serwer HTTP: parametry, kody błędów, nagłówki i wątek skanujący."""

import logging
import sys
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from html import escape
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.config import (
    MAX_CROP,
    MAX_INTERVAL,
    MAX_QUALITY,
    MAX_SIDE,
    MIN_CROP,
    MIN_INTERVAL,
    MIN_QUALITY,
    MIN_SIDE,
    ConfigError,
    Orientation,
    Settings,
    load_settings,
)
from app.imaging import UnreadableImageError, render_jpeg
from app.library import Library

logger = logging.getLogger(__name__)

PAGE = Path(__file__).parent / "static" / "index.html"
MAX_ATTEMPTS = 5
MAX_PARALLEL_RENDERS = 2

Side = Annotated[int | None, Query(ge=MIN_SIDE, le=MAX_SIDE)]
Quality = Annotated[int, Query(ge=MIN_QUALITY, le=MAX_QUALITY)]
Crop = Annotated[int, Query(ge=MIN_CROP, le=MAX_CROP)]
Interval = Annotated[int, Query(ge=MIN_INTERVAL, le=MAX_INTERVAL)]


def create_app(settings: Settings) -> FastAPI:
    library = Library(settings.photos_dir)
    render_slots = threading.Semaphore(MAX_PARALLEL_RENDERS)
    template = PAGE.read_text(encoding="utf-8")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop = threading.Event()
        # Wątek daemon bez join(), żeby długi skan nie wstrzymywał zatrzymania serwera.
        threading.Thread(
            target=scan_periodically,
            args=(library, settings.rescan_minutes, stop),
            name="scan",
            daemon=True,
        ).start()
        yield
        stop.set()

    app = FastAPI(lifespan=lifespan, openapi_url=None)

    @app.middleware("http")
    async def no_store(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # W middleware, żeby nagłówek miały także odpowiedzi z błędem.
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def page(
        w: Side = settings.default_width,
        h: Side = settings.default_height,
        orientation: Orientation = settings.default_orientation,
        q: Quality = settings.default_quality,
        crop: Crop = settings.default_crop,
        interval: Interval = settings.default_interval,
    ) -> HTMLResponse:
        size = {name: value for name, value in (("w", w), ("h", h)) if value is not None}
        params = {**size, "orientation": orientation, "q": q, "crop": crop}
        values = {
            # Adresy względne działają też za reverse proxy z prefiksem ścieżki.
            "photo_url": f"random.jpg?{urlencode(params)}",
            "page_url": f"?{urlencode({**params, 'interval': interval})}",
            "interval": str(interval),
            "window_size": "false" if size else "true",
        }
        html = template
        for name, value in values.items():
            html = html.replace(f"{{{{{name}}}}}", escape(value))
        return HTMLResponse(html)

    @app.get("/random.jpg")
    def random_photo(
        w: Side = settings.default_width,
        h: Side = settings.default_height,
        orientation: Orientation = settings.default_orientation,
        q: Quality = settings.default_quality,
        crop: Crop = settings.default_crop,
    ) -> Response:
        for _ in range(MAX_ATTEMPTS):
            photo = library.pick(orientation)
            if photo is None:
                stats = library.stats()
                if stats.scanning and stats.photos == 0:
                    raise HTTPException(503, "Trwa skanowanie zdjęć", {"Retry-After": "5"})
                raise HTTPException(404, "Brak pasujących zdjęć")
            try:
                with render_slots:
                    content = render_jpeg(photo.path, w, h, q, crop)
            except UnreadableImageError as error:
                logger.warning("Usunięto z indeksu: %s", error)
                library.remove(photo)
                continue
            return Response(content, media_type="image/jpeg")
        raise HTTPException(503, "Nie udało się odczytać zdjęcia")

    @app.get("/health")
    def health() -> dict[str, str | int | bool]:
        return {"status": "ok", **asdict(library.stats())}

    return app


def scan_periodically(library: Library, minutes: int, stop: threading.Event) -> None:
    while True:
        try:
            library.scan()
        except Exception:
            # Nieprzewidziany błąd nie może na stałe wyłączyć odświeżania.
            logger.exception("Skanowanie przerwane")
        if minutes == 0 or stop.wait(minutes * 60):
            return


# Uvicorn konfiguruje tylko własne logi, bez tego wpisy INFO aplikacji by przepadły.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")

try:
    app = create_app(load_settings())
except ConfigError as error:
    sys.exit(f"Błąd konfiguracji: {error}")
