"""Synthetic demo data fallback used when api.openf1.org is unreachable."""
from __future__ import annotations

import numpy as np
import pandas as pd

DEMO_MEETING_KEY = 9999
DEMO_EVENT_NAME = "Monaco Grand Prix (Demo)"

DEMO_DRIVERS = [
    {"abbreviation": "VER", "full_name": "Max Verstappen", "name": "Max Verstappen", "number": "1", "team": "Red Bull Racing"},
    {"abbreviation": "LEC", "full_name": "Charles Leclerc", "name": "Charles Leclerc", "number": "16", "team": "Ferrari"},
    {"abbreviation": "NOR", "full_name": "Lando Norris", "name": "Lando Norris", "number": "4", "team": "McLaren"},
    {"abbreviation": "HAM", "full_name": "Lewis Hamilton", "name": "Lewis Hamilton", "number": "44", "team": "Mercedes"},
]

DEMO_COLORS = {
    "VER": "#3671C6",
    "LEC": "#E80020",
    "NOR": "#FF8000",
    "HAM": "#27F4D2",
}

DEMO_DRIVER_NUMBERS = {"VER": 1, "LEC": 16, "NOR": 4, "HAM": 44}

DEMO_BASE_LAPS = {"VER": 70.567, "LEC": 70.270, "NOR": 70.812, "HAM": 71.095}


def demo_schedule(year: int) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "meeting_key": DEMO_MEETING_KEY,
            "meeting_name": DEMO_EVENT_NAME,
            "location": "Monte Carlo · Demo",
            "country_name": "Monaco",
            "year": year,
        }
    ])


def demo_sessions(meeting_key: int) -> pd.DataFrame:
    return pd.DataFrame([
        {"session_key": 99991, "session_name": "Qualifying", "session_type": "Qualifying"},
        {"session_key": 99992, "session_name": "Race", "session_type": "Race"},
    ])


def _build_telemetry(driver: str, lap_seconds: float, n: int = 320) -> pd.DataFrame:
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    # Closed Monaco-inspired circuit loop
    r = 1.0 + 0.35 * np.sin(2 * t + 0.4) + 0.22 * np.cos(3 * t - 0.5) + 0.14 * np.sin(5 * t)
    x = r * np.cos(t) * 600.0
    y = r * np.sin(t) * 420.0

    dx = np.gradient(x)
    dy = np.gradient(y)
    seg = np.hypot(dx, dy)
    dist = np.cumsum(seg)
    dist = dist - dist[0]
    if dist[-1] > 0:
        dist = dist * (3337.0 / dist[-1])

    # Speed profile varies smoothly with curvature + small per-driver offset
    phase = {"VER": 0.0, "LEC": 0.02, "NOR": -0.02, "HAM": 0.04}.get(driver, 0.0)
    bias = {"VER": 1.0, "LEC": 1.012, "NOR": 0.992, "HAM": 0.985}.get(driver, 0.99)
    raw = 185 + 88 * np.sin(3 * t + phase) + 32 * np.cos(6 * t - 0.8)
    speed = np.clip(raw * bias, 68.0, 294.0)

    throttle = np.clip((speed - 85.0) / 140.0 * 100.0, 0.0, 100.0)
    dv = np.gradient(speed)
    brake = (dv < -1.2).astype(float)
    gear = np.clip(np.round(speed / 36.0), 1, 8).astype(int)
    rpm = np.clip(7800 + (speed % 42) * 105 + gear * 260, 7500, 12600)
    drs = ((speed > 245) & (throttle > 95)).astype(int) * 12

    times = pd.to_timedelta(np.linspace(0, lap_seconds, n), unit="s")
    return pd.DataFrame({
        "Distance": dist,
        "Speed": speed,
        "Throttle": throttle,
        "Brake": brake,
        "nGear": gear,
        "RPM": rpm,
        "DRS": drs,
        "X": x,
        "Y": y,
        "SessionTime": times,
    })


def demo_session_data(year: int, event: str, session: str) -> dict:
    lap_rows = []
    pos_map = {"LEC": 1, "VER": 2, "NOR": 3, "HAM": 4}
    for d in DEMO_DRIVERS:
        abbr = d["abbreviation"]
        base = DEMO_BASE_LAPS[abbr]
        for lap_num in range(1, 21):
            compound = "SOFT" if lap_num <= 10 else "MEDIUM"
            tyre_life = lap_num if lap_num <= 10 else lap_num - 10
            deg = 0.045 * tyre_life if compound == "SOFT" else 0.025 * tyre_life
            fuel = -0.03 * lap_num
            noise = 0.08 * np.sin(lap_num * 1.7 + pos_map[abbr])
            lap_s = base + deg + fuel + abs(noise)
            lap_rows.append({
                "Driver": abbr,
                "LapNumber": lap_num,
                "LapTime": pd.to_timedelta(lap_s, unit="s"),
                "Stint": 1 if lap_num <= 10 else 2,
                "Compound": compound,
                "TyreLife": tyre_life,
                "Position": pos_map[abbr],
                "IsAccurate": True,
                "Deleted": False,
                "TrackStatus": "1",
            })

    laps = pd.DataFrame(lap_rows)
    fastest_telemetry = {
        d["abbreviation"]: _build_telemetry(d["abbreviation"], DEMO_BASE_LAPS[d["abbreviation"]])
        for d in DEMO_DRIVERS
    }
    pit_stops = pd.DataFrame([
        {"driver_number": 1, "lap_number": 11, "lane_duration": 22.412},
        {"driver_number": 16, "lap_number": 11, "lane_duration": 22.185},
        {"driver_number": 4, "lap_number": 12, "lane_duration": 22.690},
        {"driver_number": 44, "lap_number": 12, "lane_duration": 22.845},
    ])
    corners = pd.DataFrame([
        {"Number": i + 1, "Distance": float(300 + i * 380)} for i in range(8)
    ])

    return {
        "drivers": DEMO_DRIVERS,
        "colors": DEMO_COLORS,
        "driver_numbers": DEMO_DRIVER_NUMBERS,
        "laps": laps,
        "telemetry": fastest_telemetry,
        "pit_stops": pit_stops,
        "corners": corners,
        "event": DEMO_EVENT_NAME,
        "session_info": {"session_name": session, "year": year, "demo_mode": True},
        "demo_mode": True,
    }
