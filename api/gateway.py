"""Cold-start gateway: answer /health instantly, load the heavy app in the background.

Uvicorn binds the port as soon as this module imports and its lifespan returns, so
/health never waits on pandas, numpy, scipy, sklearn or the OpenF1 client. The real
FastAPI app (api.main) is imported by a background task; requests that arrive before
it is ready wait briefly for it and then fall back to a 503 the frontend can replace
with its checked-in snapshot.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

STARTED_AT = time.time()
_READY_EVENT = asyncio.Event()
_STATE: dict[str, Any] = {"app": None, "error": None, "warm_seconds": None, "prewarm": "pending", "prewarm_detail": None}

# Requests that arrive while the heavy app is still importing wait this long before
# giving up, so a burst right after a wake-up is served as soon as the app is ready.
READY_WAIT_SECONDS = float(os.getenv("APEX_READY_WAIT_SECONDS", "20"))


async def _load_heavy() -> None:
    started = time.perf_counter()
    try:
        from .main import app as heavy_app  # heavy: pandas/numpy/scipy/sklearn/OpenF1 client
        _STATE["app"] = heavy_app
        _STATE["warm_seconds"] = round(time.perf_counter() - started, 2)
    except Exception as error:  # pragma: no cover - only reachable on a broken deploy
        _STATE["error"] = f"{type(error).__name__}: {error}"
    finally:
        _READY_EVENT.set()


async def _prewarm() -> None:
    """Touch the disk cache in a worker thread so the first real request is instant."""
    if os.getenv("APEX_PREWARM", "1") not in {"1", "true", "True"}:
        _STATE["prewarm"] = "skipped"
        return
    try:
        from . import main as heavy_main
        year = int(os.getenv("APEX_PREWARM_YEAR", "2024"))
        await asyncio.to_thread(heavy_main.schedule_frame, year)
        _STATE["prewarm"] = "loaded"
        _STATE["prewarm_detail"] = f"schedule {year}"
    except Exception as error:
        _STATE["prewarm"] = "skipped"
        _STATE["prewarm_detail"] = f"{type(error).__name__}: {error}"


async def _boot() -> None:
    await _load_heavy()
    if _STATE["app"] is not None:
        await _prewarm()


def _status() -> dict[str, Any]:
    app_ready = _STATE["app"] is not None
    return {
        "status": "ok",
        "official_affiliation": False,
        "source": "OpenF1 historical data",
        "uptime_seconds": round(time.time() - STARTED_AT, 2),
        "app_ready": app_ready,
        "warming": not app_ready,
        "warm_seconds": _STATE["warm_seconds"],
        "prewarm": _STATE["prewarm"],
        "prewarm_detail": _STATE["prewarm_detail"],
    }


class Gateway:
    """ASGI wrapper: /health is answered here, everything else goes to api.main."""

    def __init__(self) -> None:
        self._startup_done = False

    async def _ensure_started(self) -> None:
        if not self._startup_done:
            self._startup_done = True
            _STATE["boot_task"] = asyncio.create_task(_boot())

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            # Complete startup before the heavy import so Uvicorn binds and serves /health.
            await self._ensure_started()
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif message["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return

        if scope["type"] in {"http", "websocket"}:
            await self._ensure_started()

        if scope["type"] == "http" and scope["path"] in {"/health", "/"}:
            body = json.dumps(_status()).encode()
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"cache-control", b"no-store"],
                    [b"access-control-allow-origin", b"*"],
                    [b"content-length", str(len(body)).encode()],
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        heavy_app = _STATE["app"]
        if heavy_app is None:
            # Wait for the background import rather than failing the first request.
            try:
                await asyncio.wait_for(_READY_EVENT.wait(), timeout=READY_WAIT_SECONDS)
            except asyncio.TimeoutError:
                pass
            heavy_app = _STATE["app"]

        if heavy_app is None:
            detail = _STATE["error"] or "The telemetry service is warming up. Retry in a few seconds."
            body = json.dumps({"detail": detail, "warming": True}).encode()
            await send({
                "type": "http.response.start",
                "status": 503,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"cache-control", b"no-store"],
                    [b"access-control-allow-origin", b"*"],
                    [b"content-length", str(len(body)).encode()],
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        await heavy_app(scope, receive, send)


app = Gateway()
