#!/usr/bin/env python3
"""Capture real API responses into web/public/snapshots/default.json.

The Next.js proxy (web/src/app/api/[...path]/route.ts) serves this file while the
free Render backend is asleep, so a first visit renders a complete dashboard
instead of skeletons. Responses are copied verbatim from the API: nothing is
computed or invented here.

Usage (backend running locally or the Render URL):

    python scripts/build_snapshot.py --base http://127.0.0.1:8000
    python scripts/build_snapshot.py --base https://<service>.onrender.com --with-findings

The captured session (year, event, session, drivers) is resolved the same way the
dashboard resolves it, and the proxy only serves the snapshot for that session.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "web" / "public" / "snapshots" / "default.json"


def request_json(base: str, pathname: str, params: dict[str, object], timeout: float = 240.0):
    query = "&".join(
        f"{key}={urllib.parse.quote(str(value), safe='')}" for key, value in params.items() if value not in ("", None)
    )
    url = f"{base.rstrip('/')}{pathname}" + (f"?{query}" if query else "")
    started = time.perf_counter()
    with urllib.request.urlopen(url, timeout=timeout) as response:
        body = json.loads(response.read().decode("utf-8"))
    return body, round(time.perf_counter() - started, 2)


def snapshot_key(pathname: str, params: dict[str, object]) -> str:
    """Must match normalizeKey() in web/src/app/api/[...path]/route.ts."""
    pairs = sorted((key, str(value)) for key, value in params.items() if value not in ("", None))
    return pathname + ("?" + "&".join(f"{key}={value}" for key, value in pairs) if pairs else "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--event", default="", help="default: the event the dashboard picks (Monaco if present)")
    parser.add_argument("--session", default="", help="default: Qualifying if present, else the first session")
    parser.add_argument("--drivers", default="", help="comma separated abbreviations; default: first two from /drivers")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--with-findings", action="store_true", help="also capture /analysis/findings (slow)")
    parser.add_argument("--all-analysis", action="store_true", help="also capture every /analysis/<id> section")
    args = parser.parse_args()
    base = args.base

    endpoints: dict[str, object] = {}
    timings: dict[str, float] = {}
    errors: dict[str, str] = {}

    def capture(task: str, pathname: str, params: dict[str, object], timeout: float = 240.0, required: bool = False):
        try:
            body, seconds = request_json(base, pathname, params, timeout=timeout)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as error:
            errors[task] = f"{type(error).__name__}: {error}"
            print(f"  x {task}: {errors[task]}", file=sys.stderr)
            if required:
                raise SystemExit(f"cannot continue without {task}")
            return None
        endpoints[snapshot_key(pathname, params)] = body
        timings[task] = seconds
        print(f"  + {task}: {seconds}s, {len(json.dumps(body)) / 1024:.0f} kB")
        return body

    print(f"capturing from {base}")
    schedule = capture("schedule", "/schedule", {"year": args.year}, required=True) or {}
    events = schedule.get("events", []) if isinstance(schedule, dict) else []
    if not events:
        raise SystemExit("no events in /schedule; nothing to capture")

    event = args.event or next(
        (str(e["meeting_name"]) for e in events if "monaco" in str(e.get("meeting_name", "")).lower()),
        str(events[0]["meeting_name"]),
    )

    sessions_body = capture("sessions", "/sessions", {"year": args.year, "event": event}, required=True) or {}
    names = [str(s.get("session_name")) for s in sessions_body.get("sessions", [])] if isinstance(sessions_body, dict) else []
    session = args.session or ("Qualifying" if "Qualifying" in names else (names[0] if names else ""))

    drivers_body = capture(
        "drivers", "/drivers", {"year": args.year, "event": event, "session": session}, required=True
    ) or {}
    records = drivers_body.get("drivers", []) if isinstance(drivers_body, dict) else []
    if args.drivers:
        picks = (args.drivers.split(",") + ["", ""])[:2]
        d1, d2 = picks[0], picks[1]
    else:
        abbreviations = [str(d.get("abbreviation")) for d in records if d.get("abbreviation")]
        if len(abbreviations) < 2:
            raise SystemExit("fewer than two drivers in /drivers")
        d1, d2 = abbreviations[0], abbreviations[1]

    common: dict[str, object] = {"year": args.year, "event": event, "session": session}
    both = {**common, "driver1": d1, "driver2": d2}
    capture("lap-comparison", "/lap-comparison", {**both, "points": 600}, required=True)
    capture("track", "/track", {**both, "points": 600})
    capture("tyres", "/tyres", both)
    capture("pit-stops", "/pit-stops", both)
    capture("insights", "/insights", both)
    sections = capture("sections", "/analysis/sections", {}) or {}
    capture("teams", "/analysis/teams", common)
    if args.all_analysis:
        abbreviations = [str(d.get("abbreviation")) for d in records if d.get("abbreviation")]
        for section in sections.get("sections", []) if isinstance(sections, dict) else []:
            if section.get("kind") != "analysis":
                continue
            name = str(section.get("id"))
            capture(f"analysis:{name}:pair", f"/analysis/{name}", {**both, "drivers_csv": f"{d1},{d2}"})
            capture(f"analysis:{name}:all", f"/analysis/{name}", {**both, "drivers_csv": ",".join(abbreviations)})
    if args.with_findings:
        capture("findings", "/analysis/findings", both, timeout=900)

    snapshot = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generated_from": base,
        "note": "Verbatim API responses captured while the backend was awake; served read-only while it sleeps.",
        "session": {"year": args.year, "event": event, "session": session, "driver1": d1, "driver2": d2},
        "endpoints": endpoints,
        "timings_seconds": timings,
        "errors": errors,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\nwrote {out} ({out.stat().st_size / 1024:.0f} kB)")
    print(f"session: {args.year} · {event} · {session} · {d1} vs {d2}")
    if errors:
        print(f"not captured: {', '.join(sorted(errors))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
