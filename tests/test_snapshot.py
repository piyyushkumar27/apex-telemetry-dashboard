"""Offline snapshot contract: keys must match what the Next.js proxy looks up."""
from __future__ import annotations

import json
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parents[1] / "web" / "public" / "snapshots" / "default.json"


def test_checked_in_snapshot_matches_the_proxy_key_format():
    """scripts/build_snapshot.py must write keys the Next.js route can look up."""
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    session = snapshot["session"]
    assert session["year"] and session["event"] and session["session"]
    assert snapshot["endpoints"], "snapshot has no endpoints"
    for key in snapshot["endpoints"]:
        assert key.startswith("/"), key
        if "?" in key:
            names = [pair.split("=", 1)[0] for pair in key.split("?", 1)[1].split("&")]
            assert names == sorted(names), f"query params must be sorted: {key}"
    # The default session the dashboard resolves must be captured, or the first paint is empty.
    assert f"/lap-comparison?" in "".join(snapshot["endpoints"])
    comparison = next(key for key in snapshot["endpoints"] if key.startswith("/lap-comparison?"))
    assert f"year={session['year']}" in comparison
    assert f"session={session['session']}" in comparison
