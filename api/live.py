"""Pluggable live-data sources, replay pacing, catch-up buffering and client fan-out."""
from __future__ import annotations
import asyncio
import json
import os
import ssl
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Protocol

import httpx
import pandas as pd


class LiveSource(Protocol):
    """A source that yields source-timestamped samples incrementally."""
    real: bool
    async def start(self) -> None: ...
    async def samples_since(self, cursor: int) -> tuple[list[dict[str, Any]], int]: ...
    async def close(self) -> None: ...


def iso_timestamp(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return None
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("UTC")
        else:
            stamp = stamp.tz_convert("UTC")
        return stamp.isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def _row_value(row: Any, *names: str, default: Any = None) -> Any:
    if hasattr(row, "get"):
        for name in names:
            value = row.get(name)
            if value is not None and not (isinstance(value, float) and pd.isna(value)):
                return value
            # DataFrame columns are sometimes title-case and sometimes OpenF1 snake_case.
            for key in getattr(row, "index", []):
                if str(key).casefold() == name.casefold():
                    value = row.get(key)
                    if value is not None and not (isinstance(value, float) and pd.isna(value)):
                        return value
    return default


def build_replay_events(
    session_data: dict[str, Any],
    telemetry_by_driver: dict[str, Any],
    *,
    positions: list[dict[str, Any]] | None = None,
    intervals: list[dict[str, Any]] | None = None,
    weather: list[dict[str, Any]] | None = None,
    race_control: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Convert documented historical session rows into a timestamped replay timeline."""
    events: list[dict[str, Any]] = []
    numbers = session_data.get("driver_numbers", {})
    abbrev_by_number = {str(number): abbr for abbr, number in numbers.items()}

    def add(kind: str, date: Any, payload: dict[str, Any]) -> None:
        ts = iso_timestamp(date)
        if ts:
            events.append({"kind": kind, "timestamp": ts, "payload": payload})

    for abbr, frame in telemetry_by_driver.items():
        if frame is None or getattr(frame, "empty", True):
            continue
        for row in frame.to_dict(orient="records"):
            date = _row_value(row, "Date", "date", "Timestamp", "timestamp")
            payload = {
                "driver": abbr,
                "driver_number": numbers.get(abbr),
                "speed": _row_value(row, "Speed", "speed"),
                "throttle": _row_value(row, "Throttle", "throttle"),
                "brake": _row_value(row, "Brake", "brake"),
                "gear": _row_value(row, "nGear", "Gear", "gear"),
                "rpm": _row_value(row, "RPM", "rpm"),
                "drs": _row_value(row, "DRS", "drs"),
                "distance": _row_value(row, "Distance", "distance"),
                "x": _row_value(row, "X", "x"),
                "y": _row_value(row, "Y", "y"),
            }
            add("car_data", date, payload)

    laps = session_data.get("laps")
    if isinstance(laps, pd.DataFrame) and not laps.empty:
        for row in laps.to_dict(orient="records"):
            start = _row_value(row, "DateStart", "date_start")
            duration = _row_value(row, "LapDuration", "lap_duration", "LapTime")
            try:
                end = pd.Timestamp(start) + pd.to_timedelta(duration)
            except (TypeError, ValueError):
                end = None
            driver_number = _row_value(row, "DriverNumber", "driver_number")
            driver = _row_value(row, "Driver", "driver") or abbrev_by_number.get(str(driver_number))
            add("lap", end, {
                "driver": driver, "driver_number": driver_number,
                "lap_number": _row_value(row, "LapNumber", "lap_number"),
                "lap_time": _row_value(row, "LapDuration", "lap_duration"),
                "sector1": _row_value(row, "Sector1Time", "duration_sector_1"),
                "sector2": _row_value(row, "Sector2Time", "duration_sector_2"),
                "sector3": _row_value(row, "Sector3Time", "duration_sector_3"),
                "compound": _row_value(row, "Compound", "compound"),
                "tyre_age": _row_value(row, "TyreLife", "tyre_age_at_start"),
                "position": _row_value(row, "Position", "position"),
            })

    for kind, rows in (("position", positions or []), ("interval", intervals or []),
                       ("weather", weather or []), ("race_control", race_control or [])):
        for row in rows:
            item = dict(row)
            number = _row_value(item, "driver_number")
            if number is not None:
                item["driver"] = abbrev_by_number.get(str(number), str(number))
            add(kind, _row_value(item, "date", "Date"), item)

    stints = session_data.get("stints_raw")
    if isinstance(stints, pd.DataFrame) and not stints.empty and isinstance(laps, pd.DataFrame):
        for stint in stints.to_dict(orient="records"):
            number = _row_value(stint, "driver_number")
            first_lap = _row_value(stint, "lap_start")
            match = laps
            if number is not None and "DriverNumber" in match:
                match = match[match.DriverNumber.astype(str).eq(str(number))]
            if first_lap is not None and "LapNumber" in match:
                match = match[pd.to_numeric(match.LapNumber, errors="coerce").eq(float(first_lap))]
            if match.empty:
                continue
            row = match.iloc[0]
            start = _row_value(row, "DateStart", "date_start")
            driver = abbrev_by_number.get(str(number), str(number))
            add("stint", start, {"driver": driver, "driver_number": number,
                "lap_start": first_lap, "lap_end": _row_value(stint, "lap_end"),
                "compound": _row_value(stint, "compound"),
                "tyre_age_at_start": _row_value(stint, "tyre_age_at_start")})

    events.sort(key=lambda item: item["timestamp"])
    return events


class ReplaySource:
    """Replay historical events against a monotonic clock at 1x, 2x or 5x."""
    real = False

    def __init__(self, events: list[dict[str, Any]], speed: float = 1.0,
                 clock: Callable[[], float] = time.monotonic):
        if speed not in (1, 2, 5):
            raise ValueError("Replay speed must be 1x, 2x or 5x.")
        self.events = sorted(events, key=lambda item: item.get("timestamp", ""))
        self.speed = float(speed)
        self.clock = clock
        self.started_at = 0.0
        self.first_timestamp = pd.Timestamp(self.events[0]["timestamp"]).timestamp() if self.events else 0.0
        self._started = False

    async def start(self) -> None:
        self.started_at = self.clock()
        self._started = True

    async def samples_since(self, cursor: int) -> tuple[list[dict[str, Any]], int]:
        if not self._started:
            await self.start()
        elapsed = max(0.0, self.clock() - self.started_at) * self.speed
        ready: list[dict[str, Any]] = []
        index = max(0, cursor)
        while index < len(self.events):
            item = self.events[index]
            source_time = pd.Timestamp(item["timestamp"]).timestamp()
            if source_time - self.first_timestamp > elapsed + 1e-9:
                break
            ready.append(item)
            index += 1
        return ready, index

    async def close(self) -> None:
        return None


class ReconnectPolicy:
    """Bounded exponential retry delays shared with the browser's live reconnect tests."""
    def __init__(self, base: float = 0.5, maximum: float = 15.0):
        self.base, self.maximum, self.attempt = base, maximum, 0

    def next_delay(self) -> float:
        delay = min(self.maximum, self.base * (2 ** self.attempt))
        self.attempt += 1
        return delay

    def reset(self) -> None:
        self.attempt = 0


@dataclass
class BufferedEvent:
    event_id: int
    received_at: float
    message: dict[str, Any]


class RollingBuffer:
    """Time-bounded event history; supports cursor catch-up after reconnect."""
    def __init__(self, retention_seconds: float = 600.0, clock: Callable[[], float] = time.monotonic):
        self.retention_seconds, self.clock = retention_seconds, clock
        self.events: deque[BufferedEvent] = deque()
        self.next_id = 1

    def publish(self, message: dict[str, Any]) -> BufferedEvent:
        now = self.clock()
        item = BufferedEvent(self.next_id, now, {**message, "event_id": self.next_id})
        self.next_id += 1
        self.events.append(item)
        self.prune(now)
        return item

    def prune(self, now: float | None = None) -> None:
        current = self.clock() if now is None else now
        while self.events and current - self.events[0].received_at > self.retention_seconds:
            self.events.popleft()

    def catch_up(self, after_id: int = 0, *, seconds: float | None = None) -> list[dict[str, Any]]:
        now = self.clock()
        self.prune(now)
        threshold = now - seconds if seconds is not None else float("-inf")
        return [item.message for item in self.events
                if item.event_id > after_id and item.received_at >= threshold]


class Subscriber:
    """Bounded client queue. When slow, discard its oldest sample and keep the newest."""
    def __init__(self, maxsize: int = 128):
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize)
        self.dropped = 0

    def push(self, message: dict[str, Any]) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
                self.dropped += 1
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait(message)


class LiveHub:
    def __init__(self, retention_seconds: float = 600.0, queue_size: int = 128):
        self.buffer = RollingBuffer(retention_seconds)
        self.queue_size = queue_size
        self.subscribers: set[Subscriber] = set()

    def subscribe(self) -> Subscriber:
        sub = Subscriber(self.queue_size)
        self.subscribers.add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self.subscribers.discard(sub)

    def publish(self, message: dict[str, Any]) -> dict[str, Any]:
        item = self.buffer.publish(message)
        for sub in tuple(self.subscribers):
            sub.push(item.message)
        return item.message


class OpenF1LiveSource:
    """Single-session OpenF1 MQTT source. Credentials are read only from the process environment."""
    real = True
    HOST = "mqtt.openf1.org"
    PORT = 8883
    TOPICS = ("v1/car_data", "v1/laps", "v1/position", "v1/intervals",
              "v1/stints", "v1/weather", "v1/race_control", "v1/location")
    TOKEN_URL = "https://api.openf1.org/token"

    def __init__(self, session_key: int, username: str, password: str):
        self.session_key, self.username, self.password = int(session_key), username, password
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1024)
        self.client: Any = None
        self.connected = threading.Event()
        self.token: str | None = None
        self.token_expires = 0.0
        self.cursor = 0
        self.error: str | None = None

    async def _get_token(self) -> str:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(self.TOKEN_URL,
                data={"username": self.username, "password": self.password},
                headers={"Content-Type": "application/x-www-form-urlencoded"})
            response.raise_for_status()
            body = response.json()
        self.token = str(body["access_token"])
        self.token_expires = time.monotonic() + max(60, int(body.get("expires_in", 3600))) - 90
        return self.token

    def _on_connect(self, client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        if getattr(reason_code, "is_failure", False) or str(reason_code) not in ("Success", "0"):
            self.error = "OpenF1 MQTT authentication or connection failed."
            return
        self.connected.set()
        for topic in self.TOPICS:
            client.subscribe(topic, qos=0)

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            if not isinstance(payload, dict):
                return
            key = payload.get("session_key")
            if key is not None and int(key) != self.session_key:
                return
            kind = msg.topic.rsplit("/", 1)[-1]
            message = {"kind": kind, "timestamp": iso_timestamp(payload.get("date")), "payload": payload}
            if self.loop and not self.loop.is_closed():
                self.loop.call_soon_threadsafe(self._enqueue, message)
        except (ValueError, UnicodeDecodeError, TypeError):
            return

    def _enqueue(self, message: dict[str, Any]) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait(message)

    async def _connect(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:
            raise RuntimeError("Install paho-mqtt to enable the configured OpenF1 source.") from exc
        token = await self._get_token()
        if self.client is not None:
            await asyncio.to_thread(self.client.disconnect)
            await asyncio.to_thread(self.client.loop_stop)
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:
            client = mqtt.Client()
        client.username_pw_set(self.username, token)
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        self.connected.clear()
        self.client = client
        client.connect_async(self.HOST, self.PORT, keepalive=60)
        client.loop_start()
        ok = await asyncio.to_thread(self.connected.wait, 15.0)
        if not ok:
            raise RuntimeError(self.error or "Timed out connecting to OpenF1 MQTT.")

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        await self._connect()

    async def samples_since(self, cursor: int) -> tuple[list[dict[str, Any]], int]:
        if time.monotonic() >= self.token_expires:
            await self._connect()
        rows = []
        while True:
            try:
                rows.append(self.queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        self.cursor += len(rows)
        return rows, self.cursor

    async def close(self) -> None:
        if self.client is not None:
            await asyncio.to_thread(self.client.disconnect)
            await asyncio.to_thread(self.client.loop_stop)
            self.client = None


@dataclass
class LiveRunner:
    key: str
    mode: str
    source_factory: Callable[[], Any]
    hub: LiveHub
    source: LiveSource | None = None
    task: asyncio.Task[Any] | None = None
    state: str = "connecting"
    error: str | None = None
    finished: bool = False
    idle_at: float | None = None

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.run(), name=f"live-source-{self.key}")

    async def run(self) -> None:
        try:
            self.source = await self.source_factory()
            await self.source.start()
            self.state = "connected"
            self.hub.publish({"type": "source_state", "state": self.state,
                              "mode": self.mode, "real_live": False})
            cursor = 0
            while True:
                rows, cursor = await self.source.samples_since(cursor)
                for row in rows:
                    self.state = "connected"
                    self.hub.publish({"type": "sample", "mode": self.mode,
                                      "real_live": self.mode == "live", **row})
                if self.mode == "replay" and self.source.events and cursor >= len(self.source.events):
                    self.finished = True
                    self.state = "offline"
                    self.hub.publish({"type": "source_state", "state": self.state,
                                      "mode": self.mode, "real_live": False, "finished": True})
                    return
                if not self.hub.subscribers and self.idle_at is not None and time.monotonic() - self.idle_at > 600:
                    return
                await asyncio.sleep(.04 if rows else .15)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.error = str(exc)
            self.state = "offline"
            self.hub.publish({"type": "source_state", "state": "offline", "mode": self.mode,
                              "real_live": False, "error": self.error})
        finally:
            if self.source:
                await self.source.close()

    def subscribe(self) -> Subscriber:
        self.idle_at = None
        self.start()
        return self.hub.subscribe()

    def unsubscribe(self, sub: Subscriber) -> None:
        self.hub.unsubscribe(sub)
        if not self.hub.subscribers:
            self.idle_at = time.monotonic()


class LiveSessionManager:
    """One upstream source per session/configuration, shared by all browser clients."""
    def __init__(self):
        self.runners: dict[str, LiveRunner] = {}

    def get(self, key: str, mode: str, source_factory: Callable[[], Any]) -> LiveRunner:
        runner = self.runners.get(key)
        if runner is None or (runner.finished and mode == "live"):
            runner = LiveRunner(key, mode, source_factory, LiveHub())
            self.runners[key] = runner
        return runner


live_sessions = LiveSessionManager()


def openf1_live_credentials() -> tuple[str, str] | None:
    username = os.getenv("OPENF1_USERNAME", "").strip()
    password = os.getenv("OPENF1_PASSWORD", "")
    if username and password:
        return username, password
    return None


def source_status() -> dict[str, Any]:
    credentials = openf1_live_credentials()
    return {"replay_available": True, "live_configured": credentials is not None,
            "live_state": "configured" if credentials else "live_source_not_configured",
            "live_message": None if credentials else "Real OpenF1 live access is not configured. Replay remains available."}
