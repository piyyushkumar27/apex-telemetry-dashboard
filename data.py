"""Optional authenticated FastF1 backend; OpenF1 is the app default."""
from __future__ import annotations
import tempfile
from pathlib import Path
from typing import Any
import fastf1
import pandas as pd
from src.colors import driver_color

def enable_fastf1_cache(cache_dir: str | Path="cache") -> Path:
    """Enable FastF1's cache with a writable temporary fallback."""
    path=Path(cache_dir)
    try:
        path.mkdir(parents=True,exist_ok=True); probe=path/".write-test";probe.touch();probe.unlink()
    except OSError:
        path=Path(tempfile.gettempdir())/"f1-dashboard-cache";path.mkdir(parents=True,exist_ok=True)
    fastf1.Cache.enable_cache(str(path));return path

def season_range() -> tuple[int,int]:
    """Return the available FastF1 season bounds."""
    return 2018,pd.Timestamp.now().year

def load_schedule(year:int) -> pd.DataFrame:
    """Return the FastF1 event schedule."""
    return fastf1.get_event_schedule(int(year),include_testing=False)

def available_sessions(meeting_key:str|int,year:int|None=None) -> pd.DataFrame:
    """Return session names for a meeting, compatible with OpenF1's interface."""
    if year is None: raise ValueError("year is required for the FastF1 backend")
    schedule=load_schedule(year)
    row=schedule.loc[schedule.EventName.astype(str).eq(str(meeting_key))]
    if row.empty:return pd.DataFrame(columns=["session_name","session_type"])
    record=row.iloc[0];rows=[]
    for i in range(1,6):
        name=record.get(f"Session{i}")
        if pd.notna(name) and str(name).strip(): rows.append({"session_name":str(name),"session_type":str(name)})
    return pd.DataFrame(rows)

def _records(frame:pd.DataFrame|None)->pd.DataFrame:
    """Detach FastF1 data into a plain DataFrame."""
    return pd.DataFrame() if frame is None else frame.copy(deep=True).reset_index(drop=True)

def extract_corners(corners:pd.DataFrame|None)->pd.DataFrame:
    """Select circuit corner fields into a plain DataFrame."""
    cols=["Number","Letter","Distance"]
    if corners is None or corners.empty:return pd.DataFrame(columns=cols)
    return corners[[c for c in cols if c in corners]].copy().reset_index(drop=True)

def _plain_telemetry(lap:Any)->pd.DataFrame:
    """Combine FastF1 position and car traces for one lap."""
    try:
        car=lap.get_car_data().add_distance();pos=lap.get_pos_data()
        if pos is not None and not pos.empty:
            return _records(pos.merge(car[[c for c in ["SessionTime","Distance","Speed","nGear"] if c in car]],on="SessionTime",how="left",suffixes=("","_car")))
        return _records(car)
    except Exception:
        try:return _records(lap.get_telemetry().add_distance())
        except Exception:return pd.DataFrame()

def load_session_data(year:int,event:str,session_name:str)->dict[str,Any]:
    """Load FastF1 session data; retains legacy return keys."""
    session=fastf1.get_session(int(year),event,session_name)
    session.load(telemetry=True,laps=True,weather=True,messages=False)
    try:laps=_records(session.laps)
    except Exception as exc:raise RuntimeError(f"FastF1 returned no lap timing data: {exc}") from exc
    if laps.empty:raise RuntimeError("FastF1 returned no laps for this session.")
    drivers=[];colors={};telemetry={}
    for driver in session.drivers:
        try:info=session.get_driver(driver);abbr=str(info.get("Abbreviation",driver));team=str(info.get("TeamName","Unknown"))
        except Exception:abbr=str(driver);team="Unknown"
        drivers.append({"abbreviation":abbr,"number":str(driver),"team":team});colors[abbr]=driver_color(session,abbr)
        try:
            group=laps.loc[laps.Driver.eq(abbr)].dropna(subset=["LapTime"])
            if not group.empty:telemetry[abbr]=_plain_telemetry(group.loc[group.LapTime.idxmin()])
        except Exception:telemetry[abbr]=pd.DataFrame()
    try:corners=extract_corners(session.get_circuit_info().corners)
    except Exception:corners=pd.DataFrame(columns=["Number","Letter","Distance"])
    try:weather=_records(session.weather_data)
    except Exception:weather=pd.DataFrame()
    return {"laps":laps,"drivers":drivers,"colors":colors,"telemetry":telemetry,"corners":corners,"weather":weather,"pit_stops":pd.DataFrame(),"event":event,"year":int(year),"session_name":session_name}

def load_session(year:int,event:str,session_name:str)->dict[str,Any]:
    """Backend-compatible alias for loading a session."""
    return load_session_data(year,event,session_name)

def load_driver_telemetry(session:dict[str,Any],driver:str)->pd.DataFrame:
    """Return one driver's preloaded fastest-lap telemetry."""
    return session.get("telemetry",{}).get(driver,pd.DataFrame())

def load_weather(session_key:int)->pd.DataFrame:
    """Return weather already loaded with the FastF1 session."""
    return pd.DataFrame()
