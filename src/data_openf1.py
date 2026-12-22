"""OpenF1 historical-data backend (public REST API, no account credentials)."""
from __future__ import annotations
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import numpy as np
import pandas as pd
import requests

BASE_URL = "https://api.openf1.org/v1"
# APEX_CACHE_DIR overrides the repo-local cache (use a temp dir on hosts with ephemeral disks).
CACHE_DIR = Path(os.getenv("APEX_CACHE_DIR") or Path(__file__).resolve().parents[1] / "cache") / "openf1"
REQUEST_TIMEOUT = (5, 25)
MAX_RETRIES = 3
MIN_REQUEST_INTERVAL = 2.05  # Free API tier: up to 3/s and 30/min; 2.05s keeps under both.
_lock = threading.Lock()
_last_request = 0.0

class OpenF1Error(RuntimeError):
    """Base class for friendly OpenF1 loading errors."""
class SessionUnavailableError(OpenF1Error):
    """The requested event/session or its historical records are absent."""
class RateLimitedError(OpenF1Error):
    """OpenF1 continued returning HTTP 429 after bounded retries."""
class NetworkUnavailableError(OpenF1Error):
    """OpenF1 could not be reached after bounded retries."""


def _cache_path(url: str) -> Path:
    """Return the deterministic disk-cache file for one complete request URL."""
    digest=hashlib.sha256(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.json"


def _canonical_url(endpoint: str, params: dict[str, Any] | None) -> str:
    """Build a stable cache key URL from an endpoint and query parameters."""
    query=urlencode(sorted((str(k),str(v)) for k,v in (params or {}).items()))
    return f"{BASE_URL}/{endpoint}" + (f"?{query}" if query else "")


def _pace() -> None:
    """Apply a process-wide gap between outbound calls, including retries."""
    global _last_request
    with _lock:
        now=time.monotonic()
        delay=MIN_REQUEST_INTERVAL-(now-_last_request)
        if delay>0: time.sleep(delay)
        _last_request=time.monotonic()


def get_json(endpoint: str, params: dict[str, Any] | None=None) -> list[dict[str, Any]]:
    """Fetch and disk-cache a JSON list with timeouts, pacing and bounded retries."""
    url=_canonical_url(endpoint,params)
    path=_cache_path(url)
    try:
        if path.exists():
            with path.open("r",encoding="utf-8") as fh: return json.load(fh)
    except (OSError,json.JSONDecodeError):
        pass
    last_error: Exception | None=None
    for attempt in range(MAX_RETRIES+1):
        _pace()
        try:
            response=requests.get(f"{BASE_URL}/{endpoint}",params=params or {},timeout=REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            last_error=exc
            if attempt>=MAX_RETRIES: raise NetworkUnavailableError(f"OpenF1 network request failed: {exc}") from exc
            time.sleep(min(8.0,0.75*(2**attempt)))
            continue
        if response.status_code==429:
            last_error=RateLimitedError("OpenF1 rate limit (HTTP 429).")
            if attempt>=MAX_RETRIES: raise RateLimitedError("OpenF1 rate limit remained after retries; wait before retrying.")
            retry_after=response.headers.get("Retry-After")
            try: backoff=float(retry_after) if retry_after else min(8.0,1.0*(2**attempt))
            except (TypeError,ValueError): backoff=min(8.0,1.0*(2**attempt))
            time.sleep(backoff)
            continue
        if 500<=response.status_code<=599:
            last_error=NetworkUnavailableError(f"OpenF1 server error HTTP {response.status_code}.")
            if attempt>=MAX_RETRIES: raise last_error
            time.sleep(min(8.0,0.75*(2**attempt)))
            continue
        if response.status_code==404:
            # OpenF1 uses a not-found response for valid filters with no rows; cache that response too.
            try:
                CACHE_DIR.mkdir(parents=True,exist_ok=True)
                with path.open("w",encoding="utf-8") as fh: json.dump([],fh)
            except OSError: pass
            return []
        try: response.raise_for_status()
        except requests.HTTPError as exc:
            raise OpenF1Error(f"OpenF1 rejected {endpoint} (HTTP {response.status_code}).") from exc
        try: data=response.json()
        except (ValueError,json.JSONDecodeError) as exc:
            raise OpenF1Error(f"OpenF1 returned invalid JSON for {endpoint}.") from exc
        if isinstance(data,dict): data=[data]
        if not isinstance(data,list): raise OpenF1Error(f"Unexpected response shape from OpenF1 /{endpoint}.")
        try:
            CACHE_DIR.mkdir(parents=True,exist_ok=True)
            tmp=path.with_suffix(".tmp")
            with tmp.open("w",encoding="utf-8") as fh: json.dump(data,fh,separators=(",",":"))
            os.replace(tmp,path)
        except OSError:
            # The in-memory Streamlit cache still protects a session if disk is read-only.
            pass
        return data
    raise NetworkUnavailableError(f"OpenF1 request failed: {last_error}")


def season_range() -> tuple[int,int]:
    """OpenF1 historical coverage starts at 2023; return available year bounds."""
    return 2023,datetime.now(timezone.utc).year


def load_schedule(year: int) -> pd.DataFrame:
    """Return OpenF1 meetings for a season, ordered by date."""
    if int(year)<2023: return pd.DataFrame()
    frame=pd.DataFrame(get_json("meetings",{"year":int(year)}))
    if not frame.empty and "meeting_name" in frame:
        frame=frame.loc[~frame.meeting_name.astype(str).str.contains("Testing",case=False,na=False)]
    if not frame.empty and "date_start" in frame: frame=frame.sort_values("date_start").reset_index(drop=True)
    return frame


def available_sessions(meeting_key: int | str) -> pd.DataFrame:
    """Return session records for one OpenF1 meeting key."""
    frame=pd.DataFrame(get_json("sessions",{"meeting_key":int(meeting_key)}))
    if not frame.empty and "date_start" in frame: frame=frame.sort_values("date_start").reset_index(drop=True)
    return frame


def _seconds(value: Any) -> float:
    """Normalize an OpenF1 duration into seconds."""
    try: return float(value)
    except (TypeError,ValueError): return np.nan


def build_laps_frame(lap_rows: list[dict[str,Any]], driver_rows: list[dict[str,Any]], stint_rows: list[dict[str,Any]], pit_rows: list[dict[str,Any]]) -> pd.DataFrame:
    """Map documented OpenF1 lap/stint/pit fields into dashboard-compatible columns."""
    columns=["Driver","DriverNumber","LapNumber","LapTime","Sector1Time","Sector2Time","Sector3Time","DateStart","LapDuration","Stint","Compound","TyreLife","PitInTime","PitOutTime","IsAccurate","Deleted","TrackStatus","IsPitOutLap"]
    if not lap_rows: return pd.DataFrame(columns=columns)
    abbrev={int(d["driver_number"]):d.get("name_acronym",str(d["driver_number"])) for d in driver_rows if d.get("driver_number") is not None}
    rows=[]
    for raw in lap_rows:
        try: number=int(raw.get("driver_number"))
        except (TypeError,ValueError): continue
        lapno=raw.get("lap_number"); duration=_seconds(raw.get("lap_duration"))
        if pd.isna(lapno): continue
        rows.append({"Driver":abbrev.get(number,str(number)),"DriverNumber":number,"LapNumber":int(lapno),
          "LapTime":pd.to_timedelta(duration,unit="s") if np.isfinite(duration) else pd.NaT,
          "Sector1Time":pd.to_timedelta(_seconds(raw.get("duration_sector_1")),unit="s"),
          "Sector2Time":pd.to_timedelta(_seconds(raw.get("duration_sector_2")),unit="s"),
          "Sector3Time":pd.to_timedelta(_seconds(raw.get("duration_sector_3")),unit="s"),
          "DateStart":pd.to_datetime(raw.get("date_start"),utc=True,errors="coerce"),"LapDuration":duration,
          "Stint":np.nan,"Compound":np.nan,"TyreLife":np.nan,"PitInTime":pd.NaT,
          "PitOutTime":pd.NaT,"IsAccurate":bool(np.isfinite(duration)),"Deleted":False,
          "TrackStatus":None,"IsPitOutLap":bool(raw.get("is_pit_out_lap",False))})
    out=pd.DataFrame(rows,columns=columns)
    if out.empty:return out
    out["Compound"]=out["Compound"].astype(object)
    out["PitInTime"]=pd.Series(pd.NaT,index=out.index,dtype="timedelta64[ns]")
    out["PitOutTime"]=pd.Series(pd.NaT,index=out.index,dtype="timedelta64[ns]")
    # /stints reports the compound, inclusive lap range and tyre age on the first lap.
    for stint in stint_rows:
        try: dn=int(stint.get("driver_number")); first=int(stint.get("lap_start")); last=int(stint.get("lap_end")); sn=int(stint.get("stint_number"))
        except (TypeError,ValueError): continue
        if last<first: continue
        mask=out.DriverNumber.eq(dn)&out.LapNumber.between(first,last)
        out.loc[mask,"Stint"]=sn
        out.loc[mask,"Compound"]=str(stint.get("compound") or "UNKNOWN").upper()
        age=pd.to_numeric(stint.get("tyre_age_at_start",0),errors="coerce")
        out.loc[mask,"TyreLife"]=age+(out.loc[mask,"LapNumber"]-first)
    # If a stint row is absent, keep safe defaults without inventing a compound.
    for pit in pit_rows:
        try: dn=int(pit.get("driver_number")); lapno=int(pit.get("lap_number"))
        except (TypeError,ValueError): continue
        # OpenF1 can include a pre-start pit-lane visit as an enormous lane_duration; not a race stop.
        lane_duration=_seconds(pit.get("lane_duration"))
        if np.isfinite(lane_duration) and lane_duration>180: continue
        # OpenF1 pit lap denotes the new/out-lap number; pit-in is the preceding completed lap.
        mask=out.DriverNumber.eq(dn)&out.LapNumber.eq(lapno-1)
        out.loc[mask,"PitInTime"]=pd.to_timedelta(0,unit="s")
    pitout=out.IsPitOutLap
    out.loc[pitout,"PitOutTime"]=pd.to_timedelta(0,unit="s")
    out["LapTime"]=pd.to_timedelta(out["LapDuration"],unit="s",errors="coerce")
    return out.sort_values(["Driver","LapNumber"]).reset_index(drop=True)


def apply_track_status_to_laps(laps:pd.DataFrame,status_rows:list[dict[str,Any]]|pd.DataFrame,race_control_rows:list[dict[str,Any]]|pd.DataFrame|None=None)->pd.DataFrame:
    """Attach observed OpenF1 status/control states to lap intervals; unknown remains missing."""
    out=laps.copy()
    events=[]
    status=pd.DataFrame(status_rows).copy() if isinstance(status_rows,(list,pd.DataFrame)) else pd.DataFrame()
    date_col=next((c for c in ("date","Date") if c in status),None);code_col=next((c for c in ("status","Status") if c in status),None)
    if date_col and code_col:
        for _,r in status.iterrows():
            try:code=int(r[code_col]);date=pd.to_datetime(r[date_col],utc=True,errors="coerce")
            except (TypeError,ValueError):continue
            if pd.notna(date):events.append((date,code))
    controls=pd.DataFrame(race_control_rows).copy() if isinstance(race_control_rows,(list,pd.DataFrame)) else pd.DataFrame()
    if not controls.empty and "date" in controls:
        for _,r in controls.iterrows():
            msg=str(r.get("message") or "").upper();flag=str(r.get("flag") or "").upper();cat=str(r.get("category") or "").upper()
            code=None
            if flag=="RED" or re.search(r"\bRED\s+FLAG\b",msg):code=5
            elif "VSC ENDING" in msg or "VIRTUAL SAFETY CAR ENDING" in msg:code=7
            elif "VIRTUAL SAFETY CAR" in msg or cat=="VSC":code=6
            elif "SAFETY CAR" in msg or cat in {"SAFETY CAR","SAFETYCAR"}:code=4
            elif flag in {"GREEN","CLEAR","YELLOW","DOUBLE YELLOW"}:code=1 if flag in {"GREEN","CLEAR"} else 2
            if code is None:continue
            date=pd.to_datetime(r.get("date"),utc=True,errors="coerce")
            if pd.notna(date):events.append((date,code))
    if out.empty or not events:return out
    status=pd.DataFrame(events,columns=["_date","_code"]).sort_values("_date")
    starts=pd.to_datetime(out["DateStart"],utc=True,errors="coerce")
    ends=starts+pd.to_timedelta(pd.to_numeric(out["LapDuration"],errors="coerce"),unit="s")
    codes=[]
    for start,end in zip(starts,ends):
        prior=status.loc[status["_date"].le(start),"_code"]
        active=int(prior.iloc[-1]) if not prior.empty else None
        crossed=status.loc[status["_date"].between(start,end,inclusive="both"),"_code"].astype(int).astype(str).tolist()
        codes.append(";".join(dict.fromkeys(([str(active)] if active is not None else [])+crossed)) or None)
    out["TrackStatus"]=codes
    return out


def load_session(year: int, event: str | int, session_name: str) -> dict[str,Any]:
    """Load one historical session's lightweight laps, driver, stint and pit tables."""
    schedule=load_schedule(int(year))
    if schedule.empty: raise SessionUnavailableError(f"No OpenF1 meetings are available for {year} (coverage starts in 2023).")
    if isinstance(event,(int,np.integer)) or str(event).isdigit():
        meeting=schedule.loc[schedule.meeting_key.astype(int).eq(int(event))]
    else:
        meeting=schedule.loc[schedule.meeting_name.astype(str).str.casefold().eq(str(event).casefold())]
        if meeting.empty: meeting=schedule.loc[schedule.location.astype(str).str.casefold().eq(str(event).casefold())]
    if meeting.empty: raise SessionUnavailableError(f"OpenF1 meeting '{event}' was not found for {year}.")
    m=meeting.iloc[0].to_dict(); sessions=available_sessions(int(m["meeting_key"]))
    if sessions.empty: raise SessionUnavailableError(f"OpenF1 has no session records for {m.get('meeting_name',event)}.")
    requested=str(session_name).casefold()
    candidates=sessions[sessions.session_name.astype(str).str.casefold().eq(requested)]
    if candidates.empty and requested=="sprint": candidates=sessions[sessions.session_name.astype(str).str.casefold().str.startswith("sprint")]
    if candidates.empty: raise SessionUnavailableError(f"{session_name} is unavailable for {m.get('meeting_name',event)}.")
    session=candidates.iloc[-1].to_dict(); key=int(session["session_key"])
    drivers=get_json("drivers",{"session_key":key})
    lap_rows=get_json("laps",{"session_key":key})
    stints=get_json("stints",{"session_key":key})
    pits=get_json("pit",{"session_key":key})
    results=get_json("session_result",{"session_key":key})
    grid=get_json("starting_grid",{"session_key":key}) if str(session.get("session_type","")).casefold()=="race" else []
    def optional(endpoint):
        try:return get_json(endpoint,{"session_key":key})
        except (OpenF1Error,KeyError,ValueError):return []
    track_status=optional("track_status");race_control=optional("race_control");weather=optional("weather")
    laps=build_laps_frame(lap_rows,drivers,stints,pits)
    laps=apply_track_status_to_laps(laps,track_status,race_control)
    result_pos={int(r["driver_number"]):r.get("position") for r in results if r.get("driver_number") is not None}
    grid_pos={int(r["driver_number"]):r.get("position") for r in grid if r.get("driver_number") is not None}
    laps["Position"]=laps.DriverNumber.map(result_pos)
    laps["GridPosition"]=laps.DriverNumber.map(grid_pos)
    if laps.empty: raise SessionUnavailableError(f"OpenF1 returned no lap timing rows for {m.get('meeting_name')} · {session_name}.")
    driver_list=[]; colors={}; numbers={}
    for d in drivers:
        abbr=str(d.get("name_acronym") or d.get("driver_number")); color=str(d.get("team_colour") or "dddddd").lstrip("#")
        driver_list.append({"abbreviation":abbr,"number":str(d.get("driver_number")),"team":str(d.get("team_name") or "Unknown")})
        colors[abbr]="#"+color
        numbers[abbr]=int(d["driver_number"])
    return {"laps":laps,"drivers":driver_list,"colors":colors,"telemetry":{},"corners":pd.DataFrame(columns=["Number","Letter","Distance"]),"weather":pd.DataFrame(),"pit_stops":pd.DataFrame(pits),"stints_raw":pd.DataFrame(stints),"track_status":pd.DataFrame(track_status),"race_control":pd.DataFrame(race_control),"weather":pd.DataFrame(weather),"event":str(m.get("meeting_name",event)),"year":int(year),"session_name":str(session.get("session_name",session_name)),"meeting_key":int(m["meeting_key"]),"session_key":key,"driver_numbers":numbers,"session_info":session,"meeting_info":m}


def integrate_distance(car: pd.DataFrame) -> pd.DataFrame:
    """Integrate km/h samples over UTC timestamps into cumulative distance metres."""
    if car is None or car.empty:return pd.DataFrame() if car is None else car.copy()
    out=car.copy()
    if "date" not in out or "speed" not in out:
        out["Distance"]=0.0; return out
    out["date"]=pd.to_datetime(out["date"],utc=True,errors="coerce")
    out=out.dropna(subset=["date"]).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if out.empty:
        out["Distance"]=pd.Series(dtype=float)
        return out
    speed=pd.to_numeric(out.speed,errors="coerce").fillna(0).to_numpy(float)/3.6
    dt=out.date.diff().dt.total_seconds().fillna(0).to_numpy(float)
    dt=np.clip(dt,0,2.0)
    out["Distance"]=np.cumsum((speed+np.r_[speed[0] if len(speed) else 0,speed[:-1]])*0.5*dt)
    return out


def slice_lap_telemetry(lap: dict[str,Any] | pd.Series, car_rows: list[dict[str,Any]] | pd.DataFrame, location_rows: list[dict[str,Any]] | pd.DataFrame | None=None) -> pd.DataFrame:
    """Filter one driver's car/location samples to a lap and normalize channel names."""
    start=pd.to_datetime(lap.get("DateStart",lap.get("date_start")),utc=True,errors="coerce")
    duration=_seconds(lap.get("LapDuration",lap.get("lap_duration")))
    if pd.isna(start) or not np.isfinite(duration) or duration<=0:return pd.DataFrame()
    end=start+pd.to_timedelta(duration,unit="s")
    car=pd.DataFrame(car_rows).copy()
    if car.empty or "date" not in car:return pd.DataFrame()
    car["date"]=pd.to_datetime(car.date,utc=True,errors="coerce")
    car=car.loc[car.date.between(start,end,inclusive="both")].copy()
    if car.empty:return pd.DataFrame()
    car=integrate_distance(car)
    def channel(name:str,default:float=0.0)->pd.Series:
        source=car[name] if name in car else pd.Series(default,index=car.index)
        return pd.to_numeric(source,errors="coerce").fillna(default)
    gear=channel("n_gear")
    out=pd.DataFrame({"Date":car.date,"Time":car.date-start,"SessionTime":car.date-start,"Distance":car.Distance,
      "Speed":channel("speed"),"Throttle":channel("throttle"),"Brake":(channel("brake")>0).astype(int),
      "nGear":gear,"Gear":gear})
    if location_rows is not None:
        loc=pd.DataFrame(location_rows).copy()
        if not loc.empty and "date" in loc:
            loc["date"]=pd.to_datetime(loc.date,utc=True,errors="coerce")
            loc=loc.loc[loc.date.between(start,end,inclusive="both")].dropna(subset=["date"]).sort_values("date")
            if not loc.empty:
                out=out.sort_values("Date")
                out=pd.merge_asof(out,loc[[c for c in ["date","x","y","z"] if c in loc]].sort_values("date"),left_on="Date",right_on="date",direction="nearest",tolerance=pd.Timedelta(seconds=1))
                out=out.rename(columns={"x":"X","y":"Y","z":"Z"}).drop(columns=["date"],errors="ignore")
    return out.dropna(subset=["Distance","Speed"]).reset_index(drop=True)


def rescale_distance(frame: pd.DataFrame, target_distance: float) -> pd.DataFrame:
    """Rescale one trace to a common lap length while preserving its relative profile."""
    if frame is None or frame.empty or "Distance" not in frame:return pd.DataFrame() if frame is None else frame.copy()
    out=frame.copy(); maximum=float(pd.to_numeric(out.Distance,errors="coerce").max())
    if maximum>0 and np.isfinite(target_distance):out["Distance"]*=float(target_distance)/maximum
    return out


def load_driver_telemetry(session: dict[str,Any], driver: str) -> pd.DataFrame:
    """Fetch only the selected driver's fastest-lap car and location samples on demand."""
    laps=session.get("laps",pd.DataFrame()); number=session.get("driver_numbers",{}).get(driver)
    if laps.empty or number is None:return pd.DataFrame()
    chosen=laps.loc[laps.Driver.eq(driver)&laps.LapTime.notna()&~laps.IsPitOutLap]
    if chosen.empty:chosen=laps.loc[laps.Driver.eq(driver)&laps.LapTime.notna()]
    if chosen.empty:return pd.DataFrame()
    row=chosen.loc[chosen.LapTime.idxmin()]; start=row.DateStart; end=start+pd.to_timedelta(float(row.LapDuration),unit="s")
    base={"session_key":int(session["session_key"]),"driver_number":int(number)}
    car=get_json("car_data",{**base,"date>":start.isoformat(),"date<":end.isoformat()})
    loc=get_json("location",{**base,"date>":start.isoformat(),"date<":end.isoformat()})
    return slice_lap_telemetry(row,car,loc)


def load_weather(session_key: int) -> pd.DataFrame:
    """Fetch session weather when the Weather tab is requested."""
    return pd.DataFrame(get_json("weather",{"session_key":int(session_key)}))

def load_championship(session_key: int) -> dict[str,pd.DataFrame]:
    """Load OpenF1 championship tables (available for race sessions)."""
    return {"drivers":pd.DataFrame(get_json("championship_drivers",{"session_key":int(session_key)})),
            "teams":pd.DataFrame(get_json("championship_teams",{"session_key":int(session_key)}))}

def load_schedule_data(year: int) -> pd.DataFrame:
    """Alias retained for callers that prefer an explicit data suffix."""
    return load_schedule(year)

# Compatibility name parallel to the old FastF1 backend's loader.
load_session_data = load_session
