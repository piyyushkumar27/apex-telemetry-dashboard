"""Cold-start gateway tests: /health must answer before the heavy app is imported."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

def call(scope, app_module):
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app_module.app(scope, receive, send))
    return sent


@pytest.fixture()
def gateway(monkeypatch):
    from api import gateway as module

    # Pretend the background boot already finished so the test never imports api.main.
    monkeypatch.setattr(module.app, "_startup_done", True, raising=False)
    monkeypatch.setattr(module, "_READY_EVENT", asyncio.Event(), raising=False)
    return module


def test_gateway_health_does_not_import_heavy_modules():
    """The import that binds the port must not pull pandas/scipy/scikit-learn."""
    probe = "import sys, api.gateway; print([m for m in ('pandas','numpy','scipy','sklearn') if m in sys.modules])"
    result = subprocess.run([sys.executable, "-c", probe], cwd=REPO, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]", result.stdout


def test_health_answers_while_the_app_is_still_warming(gateway, monkeypatch):
    monkeypatch.setitem(gateway._STATE, "app", None)
    sent = call({"type": "http", "method": "GET", "path": "/health", "headers": []}, gateway)
    assert sent[0]["status"] == 200
    body = json.loads(sent[1]["body"])
    assert body["status"] == "ok"
    assert body["warming"] is True
    assert body["app_ready"] is False


def test_health_reports_ready_once_the_app_is_loaded(gateway, monkeypatch):
    monkeypatch.setitem(gateway._STATE, "app", object())
    monkeypatch.setitem(gateway._STATE, "warm_seconds", 6.5)
    sent = call({"type": "http", "method": "GET", "path": "/health", "headers": []}, gateway)
    body = json.loads(sent[1]["body"])
    assert body["warming"] is False
    assert body["warm_seconds"] == 6.5


def test_other_routes_return_503_while_warming_instead_of_hanging(gateway, monkeypatch):
    monkeypatch.setitem(gateway._STATE, "app", None)
    monkeypatch.setattr(gateway, "READY_WAIT_SECONDS", 0.01, raising=False)
    sent = call({"type": "http", "method": "GET", "path": "/lap-comparison", "headers": []}, gateway)
    assert sent[0]["status"] == 503
    body = json.loads(sent[1]["body"])
    assert body["warming"] is True and body["detail"]
