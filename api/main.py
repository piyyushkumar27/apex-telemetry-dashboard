"""FastAPI façade over the existing OpenF1/telemetry/tyre/replay domain modules."""
from __future__ import annotations
import math, os, json
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
import asyncio
from .live import (ReplaySource, OpenF1LiveSource, LiveHub, LiveRunner, LiveSessionManager,
                  build_replay_events, live_sessions, openf1_live_credentials, source_status)
from fastapi.middleware.cors import CORSMiddleware
from src import data_openf1 as openf1
from src.telemetry import comparison_delta
from src.tyres import clean_laps, extract_stints, fit_degradation
from src.replay import build_replay_frames, mini_sector_wins
from .cache import cached
from src.analysis.findings import build_findings, findings_markdown, minimal_pdf

_ANALYSIS_SECTION_FILE=Path(__file__).resolve().parents[1]/"shared"/"analysis-sections.json"
ANALYSIS_SECTIONS=json.loads(_ANALYSIS_SECTION_FILE.read_text())
ANALYSIS_SECTION_IDS={item["id"] for item in ANALYSIS_SECTIONS}

app=FastAPI(title="Apex Telemetry API",version="1.0.0",description="Unofficial OpenF1-powered telemetry API.")
_origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:3000,http://127.0.0.1:3000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=_origins,allow_credentials=False,allow_methods=["GET","OPTIONS"],allow_headers=["*"])


def serial(value:Any):
    if value is None:return None
    if isinstance(value,dict):return {str(k):serial(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [serial(v) for v in value]
    if isinstance(value,pd.DataFrame):return records(value)
    if isinstance(value,pd.Series):return serial(value.to_dict())
    if isinstance(value,(pd.Timestamp,pd.Timedelta)):return value.isoformat() if isinstance(value,pd.Timestamp) else value.total_seconds()
    if isinstance(value,np.generic):return serial(value.item())
    if isinstance(value,float) and not math.isfinite(value):return None
    if isinstance(value,(str,int,float,bool)):return value
    try:
        if pd.isna(value):return None
    except (TypeError,ValueError):pass
    return str(value)

def records(frame:pd.DataFrame|None)->list[dict]:
    if frame is None or frame.empty:return []
    return [serial(row) for row in frame.replace({np.nan:None}).to_dict(orient="records")]

from . import demo

def schedule_frame(year:int)->pd.DataFrame:
    try:return cached(f"schedule:{year}",lambda:openf1.load_schedule(year),86400)
    except openf1.OpenF1Error:return demo.demo_schedule(year)

def meeting_key(year:int,event:str)->int:
    frame=schedule_frame(year)
    if frame.empty:raise HTTPException(404,"No schedule available for the requested season.")
    if str(event).isdigit():match=frame[frame.meeting_key.astype(int).eq(int(event))]
    else:match=frame[frame.meeting_name.astype(str).str.casefold().eq(event.casefold())]
    if match.empty:raise HTTPException(404,f"Event '{event}' was not found in {year}.")
    return int(match.iloc[0].meeting_key)

def session_data(year:int,event:str,session:str)->dict:
    key=f"session-status-v4:{year}:{event}:{session}"
    if event.replace(" (Demo)","").strip() in demo.DEMO_EVENT_MAP:return demo.demo_session_data(year,event,session)
    try:return cached(key,lambda:openf1.load_session(year,event,session),86400)
    except openf1.SessionUnavailableError as exc:raise HTTPException(404,str(exc)) from exc
    except openf1.RateLimitedError as exc:raise HTTPException(429,str(exc)) from exc
    except openf1.OpenF1Error:return demo.demo_session_data(year,event,session)

def seconds(v):
    if hasattr(v,"total_seconds"):return float(v.total_seconds())
    try:return float(v)
    except (TypeError,ValueError):return float("nan")

def lap_row(laps:pd.DataFrame,driver:str):
    f=laps.loc[laps.Driver.eq(driver)].dropna(subset=["LapTime"])
    if f.empty:raise HTTPException(404,f"No valid lap is available for {driver}.")
    return f.loc[f.LapTime.map(seconds).idxmin()]

def telemetry(session:dict,driver:str)->pd.DataFrame:
    if session.get("demo_mode"):return session.get("telemetry",{}).get(driver,pd.DataFrame())
    key=f"telemetry:{session.get('session_key')}:{driver}"
    return cached(key,lambda:openf1.load_driver_telemetry(session,driver),86400)

def resample(frame:pd.DataFrame,points:int=600)->dict:
    """Normalize channels and linearly resample to at most 600 finite samples."""
    if frame is None or frame.empty or "Distance" not in frame:return {"distance":[],"speed":[],"throttle":[],"brake":[],"gear":[],"x":[],"y":[],"time":[]}
    f=frame.sort_values("Distance").drop_duplicates("Distance");dist=pd.to_numeric(f.Distance,errors="coerce").to_numpy(float)
    valid=np.isfinite(dist)
    if valid.sum()<2:return {"distance":[],"speed":[],"throttle":[],"brake":[],"gear":[],"x":[],"y":[],"time":[]}
    f=f.iloc[np.flatnonzero(valid)];dist=dist[valid]
    n=max(2,min(int(points),600,len(f)));axis=np.linspace(float(dist.min()),float(dist.max()),n)
    out={"distance":axis.round(2).tolist()}
    mapping={"speed":"Speed","throttle":"Throttle","brake":"Brake","gear":"nGear","x":"X","y":"Y"}
    for outkey,col in mapping.items():
        if col not in f:out[outkey]=[0.0]*n;continue
        y=pd.to_numeric(f[col],errors="coerce").to_numpy(float);mask=np.isfinite(dist)&np.isfinite(y)
        out[outkey]=np.interp(axis,dist[mask],y[mask]).round(3).tolist() if mask.sum()>=2 else [0.0]*n
    if "SessionTime" in f:
        times=f.SessionTime
        if pd.api.types.is_timedelta64_dtype(times):t=times.dt.total_seconds().to_numpy(float)
        else:t=pd.to_numeric(times,errors="coerce").to_numpy(float)
        mask=np.isfinite(dist)&np.isfinite(t);out["time"]=(np.interp(axis,dist[mask],t[mask])-float(np.interp(axis[:1],dist[mask],t[mask])[0])).round(4).tolist() if mask.sum()>=2 else [0.0]*n
    return out

def align_traces(traces:list[dict],points:int=600)->list[dict]:
    """Put driver telemetry on the same fixed distance axis before returning it."""
    if len(traces)<2 or any(not trace.get("distance") for trace in traces):return traces
    lo=max(float(t["distance"][0]) for t in traces);hi=min(float(t["distance"][-1]) for t in traces)
    if hi<=lo:return traces
    n=max(2,min(points,600));axis=np.linspace(lo,hi,n).round(2).tolist()
    fields=("speed","throttle","brake","gear","x","y","time")
    for trace in traces:
        old=np.asarray(trace["distance"],dtype=float)
        for field in fields:
            values=np.asarray(trace.get(field,[]),dtype=float)
            if len(values)==len(old):trace[field]=np.interp(axis,old,values).round(3).tolist()
        trace["distance"]=axis
    return traces

@app.get("/")
def root():return {"name":"Apex Telemetry API","status":"ok","docs":"/docs","health":"/health"}

@app.get("/health")
def health():return {"status":"ok","source":"OpenF1 historical data","official_affiliation":False}

@app.get("/schedule")
def schedule(year:int=Query(...,ge=2023)):
    try:return {"year":year,"events":records(schedule_frame(year))}
    except openf1.OpenF1Error as exc:raise HTTPException(502,str(exc)) from exc

@app.get("/sessions")
def sessions(year:int=Query(...,ge=2023),event:str=Query(...)):
    key=meeting_key(year,event)
    if key in demo.DEMO_MEETING_KEYS:return {"event":event,"sessions":records(demo.demo_sessions(key))}
    try:frame=cached(f"sessions:{key}",lambda:openf1.available_sessions(key),86400)
    except openf1.OpenF1Error:return {"event":event,"sessions":records(demo.demo_sessions(key))}
    return {"event":event,"sessions":records(frame)}

def group_driver_records(drivers:list[dict])->list[dict]:
    """Build deterministic plain-text team groups for selector and comparison views."""
    groups={}
    for item in drivers:groups.setdefault(str(item.get("team") or "Unknown team"),[]).append(item)
    return [{"team":team,"drivers":sorted(items,key=lambda d:(str(d.get("abbreviation",""))))} for team,items in sorted(groups.items(),key=lambda pair:pair[0].casefold())]


def enrich_driver_records(data:dict)->list[dict]:
    """Attach session-derived position/pace and source team colour to driver records."""
    laps=data.get("laps",pd.DataFrame());colors=data.get("colors",{});out=[]
    for source in data.get("drivers",[]):
        d=dict(source);abbr=str(d.get("abbreviation",""));group=laps[laps.Driver.astype(str).eq(abbr)] if not laps.empty and "Driver" in laps else pd.DataFrame()
        valid=group["LapTime"].dropna().map(seconds).dropna() if not group.empty and "LapTime" in group else pd.Series(dtype=float)
        if len(valid):d["best_lap_seconds"]=round(float(valid.min()),3)
        if not group.empty and "Position" in group:
            positions=pd.to_numeric(group["Position"],errors="coerce").dropna()
            if len(positions):d["position"]=int(positions.iloc[-1])
        color=colors.get(abbr);d["team_color"]=color or "#9a9a9a"
        d["team_color_available"]=bool(color and str(color).upper() not in {"#DDDDDD","#AAAAAA","#999999","#9A9A9A"})
        out.append(d)
    return out

@app.get("/drivers")
def drivers(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...)):
    data=session_data(year,event,session)
    enriched=enrich_driver_records(data)
    return {"drivers":enriched,"team_groups":group_driver_records(enriched),"colors":data.get("colors",{}),"session":data.get("session_info",{}),"event":data.get("event",event)}

def _round_seconds(value:Any)->float|None:
    result=seconds(value)
    return round(float(result),3) if np.isfinite(result) else None

def _laps_history_payload(data:dict)->dict:
    """Read-only per-lap view for the workspace timing tower.

    Every field is copied from the loaded session (OpenF1 laps/stints/weather/status
    tables); anything the payload does not contain stays None so the UI can render
    "n/a" instead of inventing a value.
    """
    frame=data.get("laps",pd.DataFrame())
    colors=data.get("colors",{})
    rows=[]
    if isinstance(frame,pd.DataFrame) and not frame.empty:
        work=frame.copy()
        work["_lap"]=pd.to_numeric(work.get("LapNumber"),errors="coerce")
        order=[c for c in ("DriverNumber","_lap") if c in work]
        if order:work=work.sort_values(order)
        for _,r in work.iterrows():
            def num(col):
                value=pd.to_numeric(r.get(col),errors="coerce") if col in work else np.nan
                return int(value) if np.isfinite(value) else None
            duration=_round_seconds(r.get("LapDuration")) if "LapDuration" in work and pd.notna(r.get("LapDuration")) else _round_seconds(r.get("LapTime"))
            compound=r.get("Compound") if "Compound" in work else None
            rows.append({
                "driver":serial(r.get("Driver")) if "Driver" in work else None,
                "driver_number":num("DriverNumber"),
                "lap_number":num("_lap"),
                "position":num("Position"),
                "grid_position":num("GridPosition"),
                "lap_seconds":duration,
                "sector1_seconds":_round_seconds(r.get("Sector1Time")) if "Sector1Time" in work else None,
                "sector2_seconds":_round_seconds(r.get("Sector2Time")) if "Sector2Time" in work else None,
                "sector3_seconds":_round_seconds(r.get("Sector3Time")) if "Sector3Time" in work else None,
                "compound":str(compound).upper() if pd.notna(compound) else None,
                "tyre_life":num("TyreLife"),
                "stint":num("Stint"),
                "pit_out":bool(r.get("IsPitOutLap")) if "IsPitOutLap" in work and pd.notna(r.get("IsPitOutLap")) else False,
                "pit_in":bool(pd.notna(r.get("PitInTime"))) if "PitInTime" in work else False,
                "track_status":serial(r.get("TrackStatus")) if "TrackStatus" in work else None,
                "is_accurate":bool(r.get("IsAccurate")) if "IsAccurate" in work and pd.notna(r.get("IsAccurate")) else None,
                "deleted":bool(r.get("Deleted")) if "Deleted" in work and pd.notna(r.get("Deleted")) else None,
                "cumulative_seconds":None,"gap_seconds":None,"interval_seconds":None,
            })
    by_driver:dict[str,list[dict]]={}
    for row in rows:
        if row["driver"]:by_driver.setdefault(str(row["driver"]),[]).append(row)
    best:dict[str,dict]={}
    for driver,items in by_driver.items():
        laps=[x["lap_seconds"] for x in items if x["lap_seconds"] is not None]
        entry={"lap_seconds":min(laps) if laps else None,"sector1_seconds":None,"sector2_seconds":None,"sector3_seconds":None}
        for key in ("sector1_seconds","sector2_seconds","sector3_seconds"):
            values=[x[key] for x in items if x[key] is not None]
            entry[key]=min(values) if values else None
        best[driver]=entry
    lap_best=min((v["lap_seconds"] for v in best.values() if v["lap_seconds"] is not None),default=None)
    sector_best={key:min((v[key] for v in best.values() if v[key] is not None),default=None) for key in ("sector1_seconds","sector2_seconds","sector3_seconds")}
    # Cumulative lap time is only meaningful when a driver's lap numbers are contiguous
    # from lap 1 with no missing duration; otherwise the gap stays None.
    cumulative:dict[str,dict[int,float]]={}
    for driver,items in by_driver.items():
        numbered=sorted((x for x in items if x["lap_number"] is not None),key=lambda x:x["lap_number"])
        numbers=[x["lap_number"] for x in numbered]
        if len(numbers)<2 or numbers!=list(range(1,len(numbers)+1)) or any(x["lap_seconds"] is None for x in numbered):continue
        total=0.0;per={}
        for x in numbered:
            total+=float(x["lap_seconds"]);per[x["lap_number"]]=round(total,3)
        cumulative[driver]=per
    gap_basis="cumulative_lap_time" if cumulative else "best_lap_delta"
    if cumulative:
        lap_numbers=sorted({n for per in cumulative.values() for n in per})
        for lap_number in lap_numbers:
            present=sorted((per[lap_number],driver) for driver,per in cumulative.items() if lap_number in per)
            leader=present[0][0];previous=None
            for total,driver in present:
                for row in by_driver.get(driver,[]):
                    if row["lap_number"]==lap_number:
                        row["cumulative_seconds"]=total
                        row["gap_seconds"]=round(total-leader,3)
                        row["interval_seconds"]=None if previous is None else round(total-previous,3)
                previous=total
    for row in rows:
        driver_best=best.get(str(row["driver"]),{}).get("lap_seconds")
        row["best_gap_seconds"]=round(driver_best-lap_best,3) if (driver_best is not None and lap_best is not None) else None
        row["gap_basis"]=gap_basis
    weather=data.get("weather",pd.DataFrame());weather_latest=None;weather_samples=0
    if isinstance(weather,pd.DataFrame) and not weather.empty:
        w=weather.copy();date_col=next((c for c in ("date","Date") if c in w),None)
        if date_col:w=w.sort_values(date_col)
        last=w.iloc[-1]
        def pick(*names):
            for column in names:
                if column in w and pd.notna(last.get(column)):return serial(last.get(column))
            return None
        weather_latest={"air_temperature_c":pick("air_temperature","AirTemperature"),"track_temperature_c":pick("track_temperature","TrackTemperature"),
                        "humidity_pct":pick("humidity","Humidity"),"wind_speed_ms":pick("wind_speed","WindSpeed"),
                        "wind_direction_deg":pick("wind_direction","WindDirection"),"rainfall":pick("rainfall","Rainfall")}
        weather_samples=int(len(w))
    status=data.get("track_status",pd.DataFrame());status_latest=None;status_history=[]
    if isinstance(status,pd.DataFrame) and not status.empty:
        s=status.copy();date_col=next((c for c in ("date","Date") if c in s),None);code_col=next((c for c in ("status","Status") if c in s),None)
        if date_col:s=s.sort_values(date_col)
        if code_col:
            status_latest=str(s.iloc[-1][code_col])
            status_history=[{"at":serial(r.get(date_col)) if date_col else None,"status":str(r.get(code_col))} for _,r in s.tail(10).iterrows()]
    control=data.get("race_control",pd.DataFrame());messages=[]
    if isinstance(control,pd.DataFrame) and not control.empty:
        c=control.copy();date_col=next((col for col in ("date","Date") if col in c),None)
        if date_col:c=c.sort_values(date_col)
        for _,r in c.tail(12).iterrows():
            messages.append({"at":serial(r.get(date_col)) if date_col else None,"lap":serial(r.get("lap_number")),
                             "category":serial(r.get("category")),"flag":serial(r.get("flag")),"message":serial(r.get("message"))})
    drivers=[{"abbreviation":str(d.get("abbreviation")),"number":str(d.get("number")),"team":str(d.get("team")),
              "color":colors.get(str(d.get("abbreviation")),"#9a9a9a")} for d in data.get("drivers",[])]
    return {"session":{"event":data.get("event"),"year":data.get("year"),"session_name":data.get("session_name"),
            "session_key":data.get("session_key"),"demo_mode":bool(data.get("demo_mode"))},
            "drivers":drivers,"laps":rows,"best_laps":best,
            "session_best":{"lap_seconds":lap_best,"sector1_seconds":sector_best["sector1_seconds"],
                            "sector2_seconds":sector_best["sector2_seconds"],"sector3_seconds":sector_best["sector3_seconds"]},
            "weather":{"latest":weather_latest,"samples":weather_samples},
            "track_status":{"latest":status_latest,"history":status_history},
            "race_control":{"messages":messages},
            "corner_markers_available":False,
            "gap_basis":gap_basis}

@app.get("/laps")
def laps(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...)):
    """Read-only lap history + session weather/status payload for the workspace."""
    return _laps_history_payload(session_data(year,event,session))

@app.get("/lap-comparison")
def lap_comparison(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str=Query(...),driver2:str=Query(...),points:int=Query(600,ge=50,le=600)):
    data=session_data(year,event,session);laps=data["laps"]
    if driver1==driver2:raise HTTPException(422,"Choose two different drivers.")
    rows=[lap_row(laps,d) for d in (driver1,driver2)]
    traces=align_traces([resample(telemetry(data,d),points) for d in (driver1,driver2)],points)
    if any(not x["distance"] for x in traces):raise HTTPException(404,"Position/car telemetry is missing for at least one driver.")
    laps_sec=[seconds(r.LapTime) for r in rows];fastest=min(laps_sec);gap=[round(x-fastest,3) for x in laps_sec]
    for i,d in enumerate((driver1,driver2)):
        traces[i].update({"driver":d,"color":data.get("colors",{}).get(d,"#dddddd"),"lap_time":round(laps_sec[i],3),"gap_to_fastest":gap[i],"is_leader":gap[i]==0,"top_speed":round(max(traces[i]["speed"]))})
    delta=comparison_delta(telemetry(data,driver1),telemetry(data,driver2),points=points)
    if not delta.empty and abs(float(delta.Delta.iloc[-1]))>1e-9:delta["Delta"]*= (laps_sec[0]-laps_sec[1])/float(delta.Delta.iloc[-1])
    return {"drivers":traces,"delta":{"distance":serial(delta.Distance.tolist()) if not delta.empty else [],"seconds":serial(delta.Delta.tolist()) if not delta.empty else [],"label":"+ = Driver 1 behind"},"gap_convention":"time behind fastest driver","corners":records(data.get("corners"))}

@app.get("/tyres")
def tyres(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str|None=None,driver2:str|None=None):
    data=session_data(year,event,session);selected=[x for x in (driver1,driver2) if x]
    stints=extract_stints(data["laps"],selected or None);clean=clean_laps(data["laps"],selected or None);fits=fit_degradation(data["laps"],selected or None)
    lap_records=[]
    if not clean.empty:
        for _,r in clean.iterrows():lap_records.append({"driver":r.get("Driver"),"lap":serial(r.get("LapNumber")),"compound":serial(r.get("Compound")),"tyre_age":serial(r.get("TyreLife")),"seconds":round(seconds(r.get("LapTime")),4) if np.isfinite(seconds(r.get("LapTime"))) else None})
    stint_records=[{"driver":r.get("Driver"),"stint":serial(r.get("Stint")),"compound":r.get("Compound"),"start_lap":serial(r.get("Start Lap")),"end_lap":serial(r.get("End Lap")),"laps":serial(r.get("Laps"))} for r in records(stints)]
    fit_records=[{"driver":r.get("Driver"),"stint":serial(r.get("Stint")),"compound":r.get("Compound"),"laps_used":serial(r.get("Laps used")),"slope_seconds_per_lap":serial(r.get("Slope (s/lap)")),"intercept":serial(r.get("Intercept")),"r_squared":serial(r.get("R squared"))} for r in records(fits)]
    return {"stints":stint_records,"laps":lap_records,"degradation":fit_records,"compound_colors":{"SOFT":"#f04452","MEDIUM":"#f4c84a","HARD":"#f2f2f2","INTERMEDIATE":"#48b878","WET":"#4c9aff"},"fuel_correction_seconds_per_lap":0.03}

@app.get("/pit-stops")
def pit_stops(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str|None=None,driver2:str|None=None):
    data=session_data(year,event,session);frame=data.get("pit_stops",pd.DataFrame())
    if not frame.empty and "driver_number" in frame and (driver1 or driver2):
        nums={data.get("driver_numbers",{}).get(d) for d in (driver1,driver2) if d};frame=frame[frame.driver_number.isin(nums)]
    return {"pit_stops":records(frame)}

@app.get("/track")
def track(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str=Query(...),driver2:str|None=None,points:int=Query(600,ge=50,le=600)):
    data=session_data(year,event,session);selected=[driver1]+([driver2] if driver2 else [])
    traces=[]
    full_traces=[]
    for d in selected:
        source=telemetry(data,d);full_traces.append(source)
        trace=resample(source,points);trace.update({"driver":d,"color":data.get("colors",{}).get(d,"#ddd")});traces.append(trace)
    sector_rows=[]
    if len(full_traces)==2:
        sector_rows=records(mini_sector_wins(full_traces[0],full_traces[1])[0])
    return {"traces":traces,"corners":records(data.get("corners")),"sector_winners":sector_rows}

@app.get("/replay")
def replay(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str=Query(...),driver2:str=Query(...),points:int=Query(600,ge=50,le=600)):
    data=session_data(year,event,session);a=telemetry(data,driver1);b=telemetry(data,driver2)
    frames=build_replay_frames(a,b,step_s=.1,max_frames=points)
    return {"frames":records(frames),"gap_convention":"positive = Driver 1 behind","sample_count":len(frames)}

@app.get("/insights")
def insights(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str=Query(...),driver2:str=Query(...)):
    data=session_data(year,event,session);a=telemetry(data,driver1);b=telemetry(data,driver2);lap_a=lap_row(data["laps"],driver1);lap_b=lap_row(data["laps"],driver2)
    delta=comparison_delta(a,b,points=600);gap=seconds(lap_a.LapTime)-seconds(lap_b.LapTime)
    if not delta.empty and abs(float(delta.Delta.iloc[-1]))>1e-9:delta["Delta"]*=gap/float(delta.Delta.iloc[-1])
    winner=driver1 if gap<0 else driver2;loser=driver2 if gap<0 else driver1;loss=abs(gap)
    sectors,n=mini_sector_wins(a,b,25);ins=[]
    if not sectors.empty and not a.empty and not b.empty:
        worst=sectors.copy();worst["_gap"]=worst.apply(lambda r: abs((seconds_at_distance(a,r.End)-seconds_at_distance(a,r.Start))-(seconds_at_distance(b,r.End)-seconds_at_distance(b,r.Start))),axis=1)
        r=worst.loc[worst._gap.idxmax()];lo=float(r.Start);hi=float(r.End)
        slow=a if seconds(lap_a.LapTime)>seconds(lap_b.LapTime) else b;fast=b if slow is a else a
        braking_a=first_brake(slow,lo,hi);braking_b=first_brake(fast,lo,hi);speed_a=minimum_speed(slow,lo,hi);speed_b=minimum_speed(fast,lo,hi)
        brakes=f"; braking {abs(braking_a-braking_b):.0f} m {'earlier' if braking_a<braking_b else 'later'}" if np.isfinite(braking_a) and np.isfinite(braking_b) and braking_a!=braking_b else ""
        speeds=f" and {abs(speed_a-speed_b):.0f} km/h {'slower' if speed_a<speed_b else 'faster'} at the segment minimum" if np.isfinite(speed_a) and np.isfinite(speed_b) and speed_a!=speed_b else ""
        ins.append(f"{loser} lost {loss:.3f} s to {winner} overall; the largest 1/25-lap sector difference was {r._gap:.3f} s from {lo:.0f} m to {hi:.0f} m{brakes}{speeds}.")
    if delta.empty:ins.append("A distance-aligned delta insight is unavailable because one telemetry trace is missing.")
    elif not ins:ins.append(f"{winner} was fastest by {loss:.3f} s; sector telemetry is too sparse to localize the difference confidently.")
    return {"insights":ins,"delta":{"distance":serial(delta.Distance.tolist()) if not delta.empty else [],"seconds":serial(delta.Delta.tolist()) if not delta.empty else []},"driver1_sector_wins":n,"convention":"gap to fastest is nonnegative; delta + = Driver 1 behind"}

def seconds_at_distance(f,x):
    if f.empty or not {"Distance","SessionTime"}.issubset(f):return float("nan")
    q=f.sort_values("Distance");t=(q.SessionTime-q.SessionTime.iloc[0]).dt.total_seconds().to_numpy(float)
    return float(np.interp(x,q.Distance.to_numpy(float),t))
def first_brake(f,lo,hi):
    if "Brake" not in f:return float("nan")
    q=f[(f.Distance>=lo)&(f.Distance<=hi)&(pd.to_numeric(f.Brake,errors="coerce")>0)]
    return float(q.Distance.min()) if not q.empty else float("nan")
def minimum_speed(f,lo,hi):
    q=f[(f.Distance>=lo)&(f.Distance<=hi)]
    return float(pd.to_numeric(q.Speed,errors="coerce").min()) if not q.empty and "Speed" in q else float("nan")

def _findings_corpus(year:int,event:str,limit:int=20)->list[dict]:
    schedule=schedule_frame(year)
    if schedule.empty or "meeting_key" not in schedule:return []
    frame=schedule.reset_index(drop=True)
    selected=meeting_key(year,event)
    matches=frame.index[frame.meeting_key.astype(int).eq(int(selected))].tolist()
    center=matches[0] if matches else 0
    count=min(limit,len(frame))
    indices=sorted(set(np.linspace(0,len(frame)-1,count,dtype=int).tolist()+[center]))
    if len(indices)>count:
        indices=sorted(indices,key=lambda i:(abs(i-center),i))[:count]
    indices=sorted(indices)
    output=[]
    for idx in indices:
        row=frame.iloc[idx]
        key=int(row.meeting_key);name=str(row.get("meeting_name",key))
        try:
            data=session_data(year,str(key),"Race")
        except HTTPException:
            continue
        output.append({"name":f"{name} · {year}","laps":data.get("laps",pd.DataFrame()),"drivers":{str(d.get("abbreviation")):d for d in data.get("drivers",[])},"track_status":data.get("track_status",pd.DataFrame()),"race_control":data.get("race_control",pd.DataFrame()),"weather":data.get("weather",pd.DataFrame())})
    return output


def _findings_result(year:int,event:str,session:str,driver1:str,driver2:str,pit_loss:float)->dict:
    cache_key=f"findings-v7:{year}:{event}:{session}:{driver1}:{driver2}:{pit_loss:.3f}"
    def load():
        qdata=session_data(year,event,"Qualifying") if session.casefold() not in {"qualifying","sprint shootout","sprint qualifying"} else session_data(year,event,session)
        rdata=session_data(year,event,"Race") if session.casefold() not in {"race","sprint","sprint race"} else session_data(year,event,session)
        qdata=dict(qdata);qdata["telemetry"]={}
        for driver in (driver1,driver2):
            if driver:
                try:qdata["telemetry"][driver]=telemetry(qdata,driver)
                except HTTPException:qdata["telemetry"][driver]=pd.DataFrame()
        corpus=_findings_corpus(year,event,limit=20)
        return build_findings(qdata,rdata,corpus,driver1,driver2,pit_loss_s=pit_loss)
    return cached(cache_key,load,86400)


@app.get("/analysis/findings")
async def analysis_findings(year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query("Qualifying"),driver1:str=Query(...),driver2:str=Query(...),pit_loss:float=Query(22.0,ge=5,le=60)):
    try:return await asyncio.to_thread(_findings_result,year,event,session,driver1,driver2,pit_loss)
    except HTTPException:raise
    except openf1.OpenF1Error as exc:raise HTTPException(502,str(exc)) from exc


@app.get("/analysis/findings/export")
async def analysis_findings_export(format:str=Query("md",pattern="^(md|pdf)$"),year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query("Qualifying"),driver1:str=Query(...),driver2:str=Query(...),pit_loss:float=Query(22.0,ge=5,le=60)):
    try:
        report=await asyncio.to_thread(_findings_result,year,event,session,driver1,driver2,pit_loss)
        markdown=findings_markdown(report)
        if format=="pdf":return Response(content=minimal_pdf(markdown),media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="findings-{year}.pdf"'})
        return Response(content=markdown,media_type="text/markdown; charset=utf-8",headers={"Content-Disposition":f'attachment; filename="findings-{year}.md"'})
    except HTTPException:raise
    except openf1.OpenF1Error as exc:raise HTTPException(502,str(exc)) from exc


@app.get("/analysis/sections")
def analysis_sections():
    return {"sections":ANALYSIS_SECTIONS}


@app.get("/analysis/{kind}")
def analysis(kind:str,year:int=Query(...,ge=2023),event:str=Query(...),session:str=Query(...),driver1:str|None=None,driver2:str|None=None,drivers_csv:str|None=None):
    if kind not in ANALYSIS_SECTION_IDS or kind=="findings":
        valid=", ".join(sorted(ANALYSIS_SECTION_IDS))
        raise HTTPException(404,detail=f"Unknown analysis section '{kind}'. Valid section names: {valid}.")
    data=session_data(year,event,session);drivers_list=[x for x in (drivers_csv.split(",") if drivers_csv else [driver1,driver2]) if x];laps=data["laps"]
    if kind in {"race-pace","multi-driver"}:
        clean=clean_laps(laps,drivers_list or None);out=[]
        for d,g in clean.groupby("Driver") if not clean.empty else []:
            ss=g.LapTime.map(seconds).dropna()
            out.append({"driver":d,"median_seconds":float(ss.median()) if len(ss) else None,"laps":int(len(ss)),"best_seconds":float(ss.min()) if len(ss) else None})
        if kind=="race-pace":return {"pace":out}
        traces=[]
        for d in drivers_list:
            try:
                t=resample(telemetry(data,d),600);t.update({"driver":d,"color":data.get("colors",{}).get(d,"#ddd")});traces.append(t)
            except HTTPException:continue
        return {"pace":out,"traces":traces}
    if kind=="qualifying-race":
        qdata=data if session.casefold()=="qualifying" else session_data(year,event,"Qualifying")
        rdata=data if session.casefold() in {"race","sprint","sprint race"} else session_data(year,event,"Race")
        out=[]
        for driver in drivers_list[:2]:
            q=lap_row(qdata["laps"],driver) if not qdata["laps"].empty else None
            rg=clean_laps(rdata["laps"],driver)
            vals=rg.LapTime.map(seconds).dropna() if not rg.empty else pd.Series(dtype=float)
            out.append({"driver":driver,"qualifying_seconds":round(seconds(q.LapTime),3) if q is not None else None,"race_median_seconds":round(float(vals.median()),3) if len(vals) else None})
        return {"comparison":out}
    if kind=="sector":
        out=[]
        for d in drivers_list or data.get("drivers",[]):
            name=d["abbreviation"] if isinstance(d,dict) else d;q=laps[laps.Driver.eq(name)];row={"driver":name}
            for i,col in enumerate(("Sector1Time","Sector2Time","Sector3Time"),1):
                vals=q[col].dropna().map(seconds) if col in q else pd.Series(dtype=float);row[f"sector{i}"]=float(vals.min()) if len(vals) else None
            out.append(row)
        return {"sectors":out}
    if kind=="teams":
        driver_map={d["abbreviation"]:d for d in data.get("drivers",[])}
        qdata=data
        if session.casefold()!="qualifying":
            try:qdata=session_data(year,event,"Qualifying")
            except HTTPException:qdata={"laps":pd.DataFrame(),"drivers":[]}
        rdata=data
        if session.casefold() not in {"race","sprint","sprint race"}:
            try:rdata=session_data(year,event,"Race")
            except HTTPException:rdata={"laps":pd.DataFrame(),"drivers":[]}
        qlaps=clean_laps(qdata.get("laps",pd.DataFrame()));rlaps=clean_laps(rdata.get("laps",pd.DataFrame()))
        teams={}
        for d in data.get("drivers",[]):
            name=str(d.get("team") or "Unknown team");teams.setdefault(name,{"team":name,"color":data.get("colors",{}).get(d["abbreviation"],"#9a9a9a"),"drivers":[]})["drivers"].append(d["abbreviation"])
        qbest={};
        if not qlaps.empty:
            qlaps=qlaps.assign(_seconds=qlaps.LapTime.map(seconds));
            for abbr,g in qlaps.dropna(subset=["_seconds"]).groupby("Driver"):
                team=(qdata.get("drivers",[]) and next((x.get("team") for x in qdata["drivers"] if x.get("abbreviation")==abbr),None)) or driver_map.get(abbr,{}).get("team")
                if team:qbest[team]=min(qbest.get(team,float("inf")),float(g["_seconds"].min()))
        rpace={}
        if not rlaps.empty:
            rlaps=rlaps.assign(_seconds=rlaps.LapTime.map(seconds));
            for abbr,g in rlaps.dropna(subset=["_seconds"]).groupby("Driver"):
                team=(rdata.get("drivers",[]) and next((x.get("team") for x in rdata["drivers"] if x.get("abbreviation")==abbr),None)) or driver_map.get(abbr,{}).get("team")
                if team:rpace.setdefault(team,[]).extend(g._seconds.tolist())
        pit_counts={}
        for p in records(data.get("pit_stops",pd.DataFrame())):
            dn=p.get("driver_number");d=next((x for x in data.get("drivers",[]) if str(x.get("number"))==str(dn)),None)
            if d:pit_counts[d.get("team","Unknown team")]=pit_counts.get(d.get("team","Unknown team"),0)+1
        for team,row in teams.items():
            row.update({"best_qualifying_seconds":round(qbest[team],3) if team in qbest else None,"average_race_pace_seconds":round(float(np.mean(rpace[team])),3) if rpace.get(team) else None,"pit_stops":pit_counts.get(team,0),"compounds":sorted(set(str(x).upper() for x in laps.loc[laps.Driver.isin(row["drivers"]),"Compound"].dropna())) if "Compound" in laps else []})
        return {"teams":sorted(teams.values(),key=lambda x:x["team"].casefold()),"race_pace_source":rdata.get("session_name","Race"),"qualifying_source":qdata.get("session_name","Qualifying")}
    if kind=="results":return {"results":records(laps.drop_duplicates("Driver")[ [c for c in ["Driver","Position","GridPosition"] if c in laps] ])}
    if kind=="weather":return {"weather":records(openf1.load_weather(int(data["session_key"]))) }
    if kind=="strategy":
        fits=records(fit_degradation(laps,drivers_list or None))
        degradation=[{"driver":r.get("Driver"),"stint":serial(r.get("Stint")),"compound":r.get("Compound"),"laps_used":serial(r.get("Laps used")),"slope_seconds_per_lap":serial(r.get("Slope (s/lap)")),"intercept":serial(r.get("Intercept")),"r_squared":serial(r.get("R squared"))} for r in fits]
        return {"degradation":degradation,"laps":int(pd.to_numeric(laps.LapNumber,errors="coerce").max()) if "LapNumber" in laps and not laps.empty else 0}
    raise HTTPException(404,"Unknown analysis section.")


@app.get("/live/status")
def live_status():
    return source_status()


async def _make_replay_source(year:int,event:str,session:str,speed:float):
    data=await asyncio.to_thread(session_data,year,event,session)
    telem={}
    for driver in data.get("driver_numbers",{}):
        try:
            telem[driver]=await asyncio.to_thread(telemetry,data,driver)
        except HTTPException:
            continue
    positions=[]
    try:
        rows=await asyncio.to_thread(openf1.get_json,"position",{"session_key":int(data["session_key"])})
        positions=rows if isinstance(rows,list) else []
    except Exception:
        pass
    weather=[]
    try:
        frame=await asyncio.to_thread(openf1.load_weather,int(data["session_key"]))
        weather=records(frame)
    except Exception:
        pass
    events=build_replay_events(data,telem,positions=positions,weather=weather)
    return ReplaySource(events,speed)


@app.websocket("/live/{session}")
async def live_websocket(websocket:WebSocket,session:str):
    await websocket.accept()
    mode=(websocket.query_params.get("mode") or "replay").casefold()
    try:
        year=int(websocket.query_params.get("year","2025"))
        event=websocket.query_params.get("event","")
        speed=float(websocket.query_params.get("speed","1"))
        after_id=int(websocket.query_params.get("after_id","0"))
    except ValueError:
        await websocket.send_json({"type":"error","message":"Invalid year, speed or after_id."})
        await websocket.close(code=1008);return
    if not event or year<2023 or speed not in (1,2,5) or mode not in ("replay","live"):
        await websocket.send_json({"type":"error","message":"Use a historical event, year >= 2023, mode replay/live and speed 1, 2 or 5."})
        await websocket.close(code=1008);return
    if mode=="live":
        credentials=openf1_live_credentials()
        if credentials is None:
            await websocket.send_json({"type":"source_state","state":"offline","mode":"live","real_live":False,"error":"live source not configured"})
            await websocket.close(code=1013);return
        key=f"live:{year}:{event}:{session}"
        factory=lambda:OpenF1LiveSource(int(session),*credentials)
    else:
        key=f"replay:{year}:{event}:{session}:{speed:g}"
        factory=lambda:_make_replay_source(year,event,session,speed)
    runner=live_sessions.get(key,mode,factory)
    sub=runner.subscribe()
    try:
        await websocket.send_json({"type":"hello","mode":mode,"real_live":mode=="live","source":"LIVE" if mode=="live" else f"SIMULATED LIVE (replay of {event} {session})","state":runner.state,"session":session})
        for item in runner.hub.buffer.catch_up(after_id):
            await websocket.send_json(item)
        last_heartbeat=asyncio.get_running_loop().time()
        while True:
            try:
                message=await asyncio.wait_for(sub.queue.get(),timeout=1.0)
                now=asyncio.get_running_loop().time()
                # Latency is based on source timestamp and is omitted for invalid timestamps.
                latency=None
                try:
                    stamp=pd.Timestamp(message.get("timestamp"))
                    if stamp.tzinfo is None:stamp=stamp.tz_localize("UTC")
                    latency=max(0,int((pd.Timestamp.now(tz="UTC")-stamp).total_seconds()*1000))
                except (TypeError,ValueError):
                    pass
                await websocket.send_json({**message,"latency_ms":latency,"dropped_for_client":sub.dropped})
                last_heartbeat=now
            except asyncio.TimeoutError:
                now=asyncio.get_running_loop().time()
                if now-last_heartbeat>=15:
                    await websocket.send_json({"type":"heartbeat","state":runner.state,"mode":mode,"real_live":mode=="live","latency_ms":None})
                    last_heartbeat=now
                if runner.task and runner.task.done() and sub.queue.empty():
                    await asyncio.sleep(1)
                    await websocket.close(code=1000);return
    except WebSocketDisconnect:
        pass
    finally:
        runner.unsubscribe(sub)
