"""Synthetic demo data fallback used when api.openf1.org is unreachable."""
from __future__ import annotations

import hashlib
import numpy as np
import pandas as pd

DEMO_EVENT_NAME = "Monaco Grand Prix (Demo)"

DEMO_EVENTS_2024 = [
    (9001, "Bahrain Grand Prix", "Sakhir", "Bahrain", 5412.0, 89.179),
    (9002, "Saudi Arabian Grand Prix", "Jeddah", "Saudi Arabia", 6174.0, 87.472),
    (9003, "Australian Grand Prix", "Melbourne", "Australia", 5278.0, 75.915),
    (9004, "Japanese Grand Prix", "Suzuka", "Japan", 5807.0, 88.197),
    (9005, "Chinese Grand Prix", "Shanghai", "China", 5451.0, 93.660),
    (9006, "Miami Grand Prix", "Miami", "United States", 5412.0, 87.241),
    (9007, "Emilia Romagna Grand Prix", "Imola", "Italy", 4909.0, 74.746),
    (9999, "Monaco Grand Prix", "Monte Carlo", "Monaco", 3337.0, 70.270),
    (9009, "Canadian Grand Prix", "Montreal", "Canada", 4361.0, 72.000),
    (9010, "Spanish Grand Prix", "Barcelona", "Spain", 4657.0, 71.383),
    (9011, "Austrian Grand Prix", "Spielberg", "Austria", 4318.0, 64.314),
    (9012, "British Grand Prix", "Silverstone", "United Kingdom", 5891.0, 85.819),
    (9013, "Hungarian Grand Prix", "Budapest", "Hungary", 4381.0, 75.227),
    (9014, "Belgian Grand Prix", "Spa-Francorchamps", "Belgium", 7004.0, 113.159),
    (9015, "Dutch Grand Prix", "Zandvoort", "Netherlands", 4259.0, 69.673),
    (9016, "Italian Grand Prix", "Monza", "Italy", 5793.0, 79.327),
    (9017, "Azerbaijan Grand Prix", "Baku", "Azerbaijan", 6003.0, 101.365),
    (9018, "Singapore Grand Prix", "Marina Bay", "Singapore", 4940.0, 89.525),
    (9019, "United States Grand Prix", "Austin", "United States", 5513.0, 92.330),
    (9020, "Mexico City Grand Prix", "Mexico City", "Mexico", 4304.0, 75.946),
    (9021, "São Paulo Grand Prix", "Interlagos", "Brazil", 4309.0, 71.402),
    (9022, "Las Vegas Grand Prix", "Las Vegas", "United States", 6201.0, 92.312),
    (9023, "Qatar Grand Prix", "Lusail", "Qatar", 5419.0, 80.520),
    (9024, "Abu Dhabi Grand Prix", "Yas Marina", "United Arab Emirates", 5281.0, 82.595),
]

DEMO_MEETING_KEYS = {m[0] for m in DEMO_EVENTS_2024}
DEMO_EVENT_MAP = {m[1]: m for m in DEMO_EVENTS_2024}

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
DEMO_OFFSETS = {"LEC": 0.0, "VER": 0.297, "NOR": 0.542, "HAM": 0.825}


def _event_meta(event: str) -> tuple[int, str, str, str, float, float]:
    clean = event.replace(" (Demo)", "").strip()
    if clean in DEMO_EVENT_MAP:
        return DEMO_EVENT_MAP[clean]
    return DEMO_EVENT_MAP["Monaco Grand Prix"]


def _event_seed(name: str) -> int:
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:8], 16)


def demo_schedule(year: int) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "meeting_key": key,
            "meeting_name": name,
            "location": f"{loc} · Demo",
            "country_name": country,
            "year": year,
        }
        for key, name, loc, country, _, _ in DEMO_EVENTS_2024
    ])


def demo_sessions(meeting_key: int) -> pd.DataFrame:
    return pd.DataFrame([
        {"session_key": meeting_key * 10 + 1, "session_name": "Practice 1", "session_type": "Practice"},
        {"session_key": meeting_key * 10 + 2, "session_name": "Qualifying", "session_type": "Qualifying"},
        {"session_key": meeting_key * 10 + 3, "session_name": "Race", "session_type": "Race"},
    ])


def _build_telemetry(driver: str, lap_seconds: float, track_len: float, seed: int, n: int = 320) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a2 = float(rng.uniform(0.18, 0.38))
    a3 = float(rng.uniform(0.12, 0.28))
    a5 = float(rng.uniform(0.06, 0.16))
    p2 = float(rng.uniform(0, np.pi))
    p3 = float(rng.uniform(0, np.pi))

    r = 1.0 + a2 * np.sin(2 * t + p2) + a3 * np.cos(3 * t - p3) + a5 * np.sin(5 * t + p2)
    x = r * np.cos(t) * 620.0
    y = r * np.sin(t) * 430.0

    dx = np.gradient(x)
    dy = np.gradient(y)
    seg = np.hypot(dx, dy)
    dist = np.cumsum(seg)
    dist = dist - dist[0]
    if dist[-1] > 0:
        dist = dist * (track_len / dist[-1])

    phase = {"VER": 0.0, "LEC": 0.055, "NOR": -0.05, "HAM": -0.095}.get(driver, 0.0)
    bias = {"VER": 1.0, "LEC": 1.012, "NOR": 0.992, "HAM": 0.985}.get(driver, 0.99)
    # Slight racing-line shift so both driver markers are clearly visible on the map
    t_drv = t + phase
    r = 1.0 + a2 * np.sin(2 * t_drv + p2) + a3 * np.cos(3 * t_drv - p3) + a5 * np.sin(5 * t_drv + p2)
    x = r * np.cos(t_drv) * 620.0
    y = r * np.sin(t_drv) * 430.0
    raw = 195 + 92 * np.sin(3 * t_drv + p2 * 0.5) + 34 * np.cos(6 * t_drv - p3)
    speed = np.clip(raw * bias, 68.0, 326.0)

    throttle = np.clip((speed - 85.0) / 145.0 * 100.0, 0.0, 100.0)
    dv = np.gradient(speed)
    brake = (dv < -1.2).astype(float)
    gear = np.clip(np.round(speed / 39.0), 1, 8).astype(int)
    rpm = np.clip(7800 + (speed % 42) * 105 + gear * 260, 7500, 12600)
    drs = ((speed > 255) & (throttle > 95)).astype(int) * 12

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
    _, name, _, _, track_len, base_lap = _event_meta(event)
    seed = _event_seed(f"{year}:{name}")

    lap_rows = []
    pos_map = {"LEC": 1, "VER": 2, "NOR": 3, "HAM": 4}
    for d in DEMO_DRIVERS:
        abbr = d["abbreviation"]
        base = base_lap + DEMO_OFFSETS[abbr]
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
                "IsPitOutLap": False,
                "Deleted": False,
                "TrackStatus": "1",
            })

    laps = pd.DataFrame(lap_rows)
    fastest_telemetry = {
        d["abbreviation"]: _build_telemetry(
            d["abbreviation"], base_lap + DEMO_OFFSETS[d["abbreviation"]], track_len, seed
        )
        for d in DEMO_DRIVERS
    }
    pit_stops = pd.DataFrame([
        {"driver_number": 1, "lap_number": 11, "lane_duration": 22.412},
        {"driver_number": 16, "lap_number": 11, "lane_duration": 22.185},
        {"driver_number": 4, "lap_number": 12, "lane_duration": 22.690},
        {"driver_number": 44, "lap_number": 12, "lane_duration": 22.845},
    ])
    corners = pd.DataFrame([
        {"Number": i + 1, "Distance": float(track_len * (i + 1) / 9.0)} for i in range(8)
    ])

    return {
        "drivers": DEMO_DRIVERS,
        "colors": DEMO_COLORS,
        "driver_numbers": DEMO_DRIVER_NUMBERS,
        "laps": laps,
        "telemetry": fastest_telemetry,
        "pit_stops": pit_stops,
        "corners": corners,
        "event": name,
        "session_info": {"session_name": session, "year": year, "demo_mode": True},
        "demo_mode": True,
    }
