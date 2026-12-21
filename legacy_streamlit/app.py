"""Apex F1 telemetry dashboard: an unofficial OpenF1 portfolio project."""
from __future__ import annotations
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from src.config import DATA_SOURCE
if DATA_SOURCE == "openf1":
    from src import data_openf1 as backend
else:
    from src import data as backend
    backend.enable_fastf1_cache()
from src.telemetry import comparison_delta
from src.tyres import extract_stints,clean_laps,fit_degradation,COMPOUND_COLORS
from src.replay import build_replay_frames,mini_sector_wins
from src.insights import delta_insight,degradation_insight,braking_insight
from src.theme import CSS,RED,TEXT,MUTED,rgba_color
from src.race_engineer import prepare_engineer_payload,render_engineer
from src.motion import motion_observer_html,track_canvas_html

st.set_page_config(page_title="Apex · F1 Telemetry",page_icon="🏁",layout="wide",initial_sidebar_state="auto")
# OpenF1 is the default and needs no account credentials. FastF1 is opt-in via src/config.py.
st.markdown(CSS,unsafe_allow_html=True)
if "intro_seen" not in st.session_state: st.session_state.intro_seen=False

def openf1_error_text(exc:Exception)->str:
    """Map OpenF1 failures to distinct user-facing statuses."""
    from src.data_openf1 import RateLimitedError,NetworkUnavailableError,SessionUnavailableError
    if isinstance(exc,RateLimitedError): return f"OpenF1 rate limit reached; wait briefly and retry. {exc}"
    if isinstance(exc,NetworkUnavailableError): return f"OpenF1 network unavailable; check your connection. {exc}"
    if isinstance(exc,SessionUnavailableError): return f"Session not available from OpenF1. {exc}"
    return str(exc)

@st.cache_data(show_spinner=False,ttl=86400)
def cached_schedule(y:int):
    """Cache event schedules by season."""
    return backend.load_schedule(y)
@st.cache_data(show_spinner=False,ttl=86400)
def cached_available_sessions(key:int|str,y:int):
    """Cache one meeting's session list."""
    return backend.available_sessions(key) if DATA_SOURCE=="openf1" else backend.available_sessions(key,y)
@st.cache_data(show_spinner=False,ttl=86400)
def cached_session(y:int,e:str,s:str):
    """Cache session tables independently of driver selection."""
    return backend.load_session(y,e,s)
@st.cache_data(show_spinner=False,ttl=86400)
def cached_driver_telemetry(session_data:dict,driver:str):
    """Load/cache telemetry only for one selected driver's fastest lap."""
    return backend.load_driver_telemetry(session_data,driver)
@st.cache_data(show_spinner=False,ttl=86400)
def cached_weather(session_data:dict):
    """Load weather lazily for the active backend."""
    return backend.load_weather(int(session_data["session_key"])) if DATA_SOURCE=="openf1" else session_data.get("weather",pd.DataFrame())
@st.cache_data(show_spinner=False,ttl=86400)
def cached_championship(session_key:int,season:int):
    """Load standings lazily for a race session."""
    if DATA_SOURCE=="openf1":return backend.load_championship(session_key)
    from fastf1.ergast import Ergast
    result=Ergast().get_driver_standings(season=season)
    drivers=result.content[0] if getattr(result,"content",None) else pd.DataFrame()
    return {"drivers":drivers,"teams":pd.DataFrame()}
with st.sidebar:
    st.title("APEX / TELEMETRY")
    reduced=st.toggle("Reduce animations",value=False)
    quick=st.toggle("Quick mode",value=False,help="Lower chart resolution and frame count for phones or slower connections.")
    show_corners=st.checkbox("Show corner numbers",value=True)
    st.divider(); st.subheader("Session")
    year_min,year_max=backend.season_range()
    year=st.selectbox("Season",list(range(year_max,year_min-1,-1)))
    st.caption("OpenF1 historical data is available from 2023 onwards." if DATA_SOURCE=="openf1" else "FastF1 coverage is available from 2018 onwards.")
    try:
        schedule=cached_schedule(int(year))
        event_col="meeting_name" if DATA_SOURCE=="openf1" else "EventName"
        races=schedule[event_col].dropna().astype(str).drop_duplicates().tolist()
    except Exception as exc:
        schedule=pd.DataFrame();races=[];st.warning(f"Schedule unavailable: {openf1_error_text(exc)}")
    race=st.selectbox("Grand Prix",races) if races else None
    if race and not schedule.empty:
        event_row=schedule.loc[schedule[event_col].astype(str).eq(race)].iloc[0]
        meeting_key=int(event_row["meeting_key"]) if DATA_SOURCE=="openf1" else race
        try:
            session_rows=cached_available_sessions(meeting_key,int(year))
            session_options=session_rows["session_name"].dropna().astype(str).drop_duplicates().tolist()
            session_options=[s for s in session_options if s in {"Race","Qualifying"} or s.lower().startswith("sprint")]
        except Exception as exc:
            session_options=[];st.warning(f"Could not load sessions for this event: {exc}")
    else:
        meeting_key=None;session_options=[]
    session_name=st.selectbox("Session",session_options) if session_options else None
    st.divider()
    with st.expander("Glossary"):
        st.markdown("**Delta:** time difference along a lap. **Stint:** consecutive laps on one tyre set. **Degradation:** lap-time change as tyres age. **Compound:** tyre type. **Undercut:** pit earlier to gain time on fresh tyres. **DRS:** adjustable rear-wing system on designated zones.")
if reduced:
    st.markdown("<style>.stApp:before,.stPlotlyChart,.driver-tower,[data-testid='stMetric'],.stTabs [data-baseweb='tab-panel']{animation:none!important;transition:none!important}</style>",unsafe_allow_html=True)
components.html(motion_observer_html(reduced),height=0)

@st.cache_data(show_spinner=False,ttl=3600)
def cached_replay(a:pd.DataFrame,b:pd.DataFrame,step:float,limit:int):
    """Cache replay frame calculations when only playback speed changes."""
    return build_replay_frames(a,b,step,limit)

def show_chart(fig, *args, **kwargs):
    """Apply a common eased data transition; transparent styling comes from the shared theme."""
    fig.update_layout(transition=dict(duration=720 if not reduced else 0,easing="cubic-in-out"))
    return st.plotly_chart(fig,*args,**kwargs)

def explain(text:str):
    with st.expander("How to read this chart"):
        st.write(text)
def insight(text:str): st.markdown(f"<div style='border-left:3px solid {RED};padding:.45rem .8rem;margin:.25rem 0 1rem;color:#d8dce2'><b>KEY INSIGHT</b>　{text}</div>",unsafe_allow_html=True)
def lap_sec(x): return float(x.total_seconds()) if hasattr(x,"total_seconds") else float(x)
def fmt_laptime(value):
    """Format a duration as broadcast-style minutes:seconds.milliseconds."""
    seconds=lap_sec(value)
    return f"{int(seconds//60)}:{seconds%60:06.3f}" if np.isfinite(seconds) else "—"
def best_lap(laps,driver):
    g=laps.loc[laps.Driver.eq(driver)].dropna(subset=["LapTime"])
    return None if g.empty else g.loc[g.LapTime.idxmin()]
def sec_chart(laps,drivers):
    f=clean_laps(laps)
    f=f[f.Driver.isin(drivers)].copy()
    if f.empty:return go.Figure()
    f["Lap seconds"]=f.LapTime.map(lambda x:x.total_seconds() if hasattr(x,"total_seconds") else pd.to_numeric(x,errors="coerce"))
    fig=go.Figure()
    for d in drivers:
        q=f[f.Driver.eq(d)]
        if q.empty:continue
        fig.add_trace(go.Box(y=q["Lap seconds"],name=d,boxpoints="outliers"))
    fig.update_layout(template="apex",yaxis_title="Lap time (s)")
    return fig

if not race or not session_name:
    st.markdown("<h1 style='display:flex;align-items:center;gap:12px'><svg width='44' height='34' viewBox='0 0 44 34'><rect x='2' y='2' width='40' height='30' rx='2' fill='#fff' stroke='#e10600' stroke-width='2'/><path fill='#e10600' d='M2 2h10v10H2zm20 0h10v10H22zM2 22h10v10H2zm20 0h10v10H22zM32 12h10v10H32zM12 12h10v10H12z'/></svg><span>APEX · F1 TELEMETRY</span></h1>",unsafe_allow_html=True)
    st.warning("No event schedule or matching session is available. Check your connection and retry.")
    if st.button("Retry schedule"): st.cache_data.clear(); st.rerun()
    st.stop()
try:
    with st.spinner(f"Loading {year} {race} {session_name} · OpenF1 historical data…"):
        data=cached_session(int(year),str(race),str(session_name))
except Exception as exc:
    st.warning(openf1_error_text(exc) if DATA_SOURCE=="openf1" else f"Session data could not be loaded from FastF1: {exc}")
    if st.button("Retry session"):
        cached_session.clear();st.rerun()
    st.stop()

laps=data.get("laps",pd.DataFrame()); drivers=[d["abbreviation"] for d in data.get("drivers",[])]
if laps.empty or not drivers: st.warning("This session has no usable lap data."); st.stop()
with st.sidebar:
    d1=st.selectbox("Driver 1",drivers,index=0)
    d2=st.selectbox("Driver 2",drivers,index=min(1,len(drivers)-1))
    more=st.multiselect("Multi-driver overlay (2–5)",drivers,default=[d1,d2] if d1!=d2 else [d1])
if d1==d2: st.warning("Select two different drivers for a head-to-head comparison."); st.stop()
colors=data.get("colors",{}); color1=colors.get(d1,"#e10600"); color2=colors.get(d2,"#00d2be")
one,two=best_lap(laps,d1),best_lap(laps,d2)
if one is None or two is None: st.warning("A selected driver has no valid lap. Choose another driver or session."); st.stop()
try:
    with st.spinner(f"Fetching selected fastest-lap telemetry for {d1} and {d2}…"):
        t1=cached_driver_telemetry(data,d1);t2=cached_driver_telemetry(data,d2)
except Exception as exc:
    t1=pd.DataFrame();t2=pd.DataFrame()
    st.warning(f"Selected-driver telemetry is unavailable; lap timing charts remain usable. {openf1_error_text(exc) if DATA_SOURCE=='openf1' else exc}")
if t1.empty or t2.empty:
    st.warning("Fastest-lap telemetry is missing for at least one driver. Lap-time based sections remain available.")
else:
    from src.data_openf1 import rescale_distance
    common_distance=float(np.mean([t1.Distance.max(),t2.Distance.max()]))
    t1=rescale_distance(t1,common_distance);t2=rescale_distance(t2,common_distance)
# Broadcast lights sequence: viewport overlay, removed after fading; once per browser session.
if not reduced and not st.session_state.intro_seen:
    components.html("""<script>
    (()=>{try{if(sessionStorage.getItem('apexLightsSeen'))return;sessionStorage.setItem('apexLightsSeen','1');
    const d=window.parent.document;if(d.getElementById('apex-lights-overlay'))return;
    const o=d.createElement('div');o.id='apex-lights-overlay';o.innerHTML='<div class="lights"><div class="lamps"><i></i><i></i><i></i><i></i><i></i></div><b>LIGHTS OUT</b></div>';
    o.style.cssText='position:fixed;inset:0;z-index:2147483647;display:grid;place-items:center;background:rgba(5,7,10,.97);color:white;opacity:1;transition:opacity .7s ease;font:700 22px Arial,sans-serif;letter-spacing:.34em';
    const st=d.createElement('style');st.textContent='#apex-lights-overlay .lamps{display:flex;gap:22px;margin-bottom:22px}#apex-lights-overlay i{display:block;width:18px;height:18px;border-radius:50%;background:#e10600;box-shadow:0 0 18px #e10600}';d.head.appendChild(st);d.body.appendChild(o);
    setTimeout(()=>{o.style.opacity='0';setTimeout(()=>{o.remove();st.remove()},750)},1100);
    }catch(e){}})();</script>""",height=0)
    st.session_state.intro_seen=True
st.markdown("<h1 style='display:flex;align-items:center;gap:12px'><svg width='44' height='34' viewBox='0 0 44 34' aria-hidden='true'><rect x='2' y='2' width='40' height='30' rx='2' fill='#fff' stroke='#e10600' stroke-width='2'/><path fill='#e10600' d='M2 2h10v10H2zm20 0h10v10H22zM2 22h10v10H2zm20 0h10v10H22zM32 12h10v10H32zM12 12h10v10H12z'/></svg><span>APEX · TELEMETRY</span></h1>",unsafe_allow_html=True)
st.caption(f"{year} · {race} · {session_name}　/　UNOFFICIAL DATA VISUALIZATION")

# Common derived tables
stints=extract_stints(laps,[d1,d2]); fits=fit_degradation(laps,[d1,d2]); delta=comparison_delta(t1,t2,points=180 if quick else 400) if not t1.empty and not t2.empty else pd.DataFrame()
official_gap=lap_sec(one.LapTime)-lap_sec(two.LapTime)
if not delta.empty and abs(float(delta.Delta.iloc[-1]))>1e-9: delta["Delta"]*=official_gap/float(delta.Delta.iloc[-1])

tabs=st.tabs(["Lap","Tyres & pits","Track & replay","Analysis","Story"])

with tabs[0]:
    st.subheader("Fastest-lap telemetry")
    if not t1.empty and not t2.empty and {"X","Y"}.issubset(t1.columns) and {"X","Y"}.issubset(t2.columns):
        try:
            engineer_payload=prepare_engineer_payload(t1,t2,d1,d2,color1,color2,data.get("corners"),600)
            components.html(render_engineer(engineer_payload,reduced),height=800,scrolling=False)
        except (ValueError,KeyError) as exc:
            st.info(f"Race engineer view unavailable for this telemetry: {exc}")
    else:
        st.info("Race engineer view needs position telemetry for both selected drivers.")
    gap_d1="LEADER" if lap_sec(one.LapTime)<=lap_sec(two.LapTime) else f"+{abs(official_gap):.3f} s"
    gap_d2="LEADER" if lap_sec(two.LapTime)<=lap_sec(one.LapTime) else f"+{abs(official_gap):.3f} s"
    speed1=float(t1.Speed.max()) if not t1.empty and "Speed" in t1 else float("nan")
    speed2=float(t2.Speed.max()) if not t2.empty and "Speed" in t2 else float("nan")
    tower_cols=st.columns(2,gap="medium")
    for col,driver,lap,color,speed,gap_value in [(tower_cols[0],d1,one.LapTime,color1,speed1,gap_d1),(tower_cols[1],d2,two.LapTime,color2,speed2,gap_d2)]:
        speed_text=f"{speed:.0f} km/h" if np.isfinite(speed) else "—"
        col.markdown(f"<div class='driver-tower' style='--team:{color}'><div class='tower-head'><span>{driver} · FASTEST LAP</span></div><div class='timing-value'>{fmt_laptime(lap)}</div><div class='tower-foot'><span>TOP SPEED <b>{speed_text}</b></span><span>GAP TO FASTEST <b>{gap_value}</b></span></div></div>",unsafe_allow_html=True)
    st.markdown('<div class="section-gap"></div>',unsafe_allow_html=True)
    explain("Distance (metres) runs left to right. Speed is in km/h, throttle is percent, and brake is 0/1 (pedal off/on). OpenF1 traces are sampled at about 3.7 Hz, so finer transients may not appear.")
    if t1.empty or t2.empty:
        st.info("Telemetry channels are missing; try a session with car telemetry.")
    else:
        fig=make_subplots(rows=3,cols=1,shared_xaxes=True,vertical_spacing=.045,row_heights=[.50,.25,.25])
        drivers_meta={d.get("abbreviation"):d for d in data.get("drivers",[])}
        team1=drivers_meta.get(d1,{}).get("team");team2=drivers_meta.get(d2,{}).get("team")
        same_team=bool(team1 and team1!="Unknown" and team1==team2)
        for driver,frame,color,lap_time in [(d1,t1,color1,one.LapTime),(d2,t2,color2,two.LapTime)]:
            name=f"{driver} {fmt_laptime(lap_time)}"
            dash="dash" if same_team and driver==d2 else "solid"
            for row,channel in enumerate(["Speed","Throttle","Brake"],start=1):
                if channel not in frame: continue
                common=dict(x=frame.Distance,y=frame[channel],name=name,legendgroup=driver,showlegend=(row==1),mode="lines",line=dict(color=color,width=2.2,dash=dash),hovertemplate=f"{driver} · {channel}: %{{y:.1f}}<extra></extra>")
                if channel=="Brake":
                    common.update(line_shape="hv",fill="tozeroy",fillcolor=rgba_color(color,.18))
                fig.add_trace(go.Scatter(**common),row=row,col=1)
        if show_corners and not data.get("corners",pd.DataFrame()).empty:
            for _,corner in data["corners"].iterrows():
                for row in [1,2,3]:
                    fig.add_vline(x=corner.Distance,line_dash="dash",line_color="rgba(170,180,192,.28)",opacity=.22,row=row,col=1)
                fig.add_annotation(x=corner.Distance,y=1,yref="paper",text=str(corner.Number),showarrow=False,opacity=.38,font=dict(size=9,color="#aeb6c2"))
        fig.update_yaxes(title_text="Speed<br>(km/h)",row=1,col=1,title_standoff=12)
        fig.update_yaxes(title_text="Throttle<br>(%)",range=[0,100],row=2,col=1,title_standoff=12)
        fig.update_yaxes(title_text="Brake<br>(off / on)",range=[0,1.05],tickvals=[0,1],ticktext=["off","on"],row=3,col=1,title_standoff=12)
        fig.update_xaxes(title_text="Distance (m)",row=3,col=1,showspikes=True,spikemode="across",spikesnap="cursor",spikethickness=1)
        fig.update_layout(template="apex",height=720,hovermode="x unified",showlegend=True,legend=dict(orientation="h",x=0,xanchor="left",y=1.04,yanchor="bottom"),margin=dict(l=70,r=18,t=86,b=48))
        show_chart(fig,width="stretch",config={"displayModeBar":False})
        insight(braking_insight(t1,d1))
    st.markdown('<div class="section-gap"></div>',unsafe_allow_html=True)
    explain("The delta curve shows cumulative time loss along distance. Convention: + = Driver 1 behind. Its endpoint is scaled to Driver 1 lap time minus Driver 2 lap time.")
    if delta.empty: st.info("Delta cannot be computed without both telemetry traces.")
    else:
        chart=go.Figure(go.Scatter(x=delta.Distance,y=delta.Delta,fill="tozeroy",line=dict(color=RED if official_gap>0 else "#00d084",width=2.2),name="Driver 1 gap (+ = behind)"));chart.add_hline(y=0,line_color="#68707c");chart.update_layout(template="apex",height=320,xaxis_title="Distance (m)",yaxis_title="Gap (s) · + = Driver 1 behind")
        show_chart(chart,width="stretch");insight(delta_insight(delta,d1,d2))

with tabs[1]:
    tyre_pit_tabs=st.tabs(["Tyre strategy","Pit stops"])
    with tyre_pit_tabs[0]:
        st.subheader("Tyre strategy")
        explain("Each stint bar reveals its real lap span through the scrubber; compound and recorded lap time follow the selected lap.")
        lap_values=pd.to_numeric(laps.get("LapNumber",pd.Series(dtype=float)),errors="coerce").dropna()
        lap_min=int(lap_values.min()) if not lap_values.empty else 1;lap_max=int(lap_values.max()) if not lap_values.empty else 1
        strategy_lap=st.slider("Strategy lap scrubber",lap_min,lap_max,lap_max,key="strategy_lap_scrubber") if lap_max>lap_min else lap_min
        lap_rows=laps[laps.Driver.isin([d1,d2])].copy();lap_rows=lap_rows[pd.to_numeric(lap_rows.get("LapNumber",pd.Series(dtype=float)),errors="coerce").eq(strategy_lap)]
        read_cols=st.columns(2)
        for col,driver in zip(read_cols,[d1,d2]):
            row=lap_rows[lap_rows.Driver.eq(driver)]
            if not row.empty:
                selected=row.iloc[0];lap_time=fmt_laptime(selected.LapTime) if pd.notna(selected.get("LapTime")) else "—"
                compound=str(selected.get("Compound","Unknown"));col.markdown(f"<div class='driver-tower' style='--team:{colors.get(driver,'#e10600')};min-height:80px'><b>{driver} · LAP {strategy_lap}</b><div class='timing-value' style='font-size:1.2rem'>{compound}　{lap_time}</div></div>",unsafe_allow_html=True)
            else: col.caption(f"{driver}: no clean lap record at lap {strategy_lap}.")
        if stints.empty: st.info("Tyre compound or lap-number data is unavailable.")
        else:
            fig=go.Figure()
            for _,s in stints.sort_values(["Driver","Start Lap"],kind="stable").iterrows():
                start_lap=int(s["Start Lap"]);end_lap=int(s["End Lap"]);total=end_lap-start_lap+1
                visible=max(0,min(total,strategy_lap-start_lap+1));compound=str(s["Compound"]);shade=COMPOUND_COLORS.get(compound,"#888")
                fig.add_trace(go.Bar(x=[total],y=[s.Driver],base=start_lap-1,orientation="h",name=f"{s['Driver']} · {compound} track",marker_color=shade,opacity=.16,showlegend=False,hoverinfo="skip"))
                fig.add_trace(go.Bar(x=[visible],y=[s.Driver],base=start_lap-1,orientation="h",name=f"{s['Driver']} · {compound}",marker_color=shade,hovertemplate=f"{s['Driver']} · {compound}<br>Laps {start_lap}–{end_lap}<br>Revealed through lap {strategy_lap}<extra></extra>"))
            fig.update_layout(template="apex",barmode="overlay",height=240,xaxis_title="Race lap",yaxis_title="",showlegend=False,transition=dict(duration=720 if not reduced else 0,easing="cubic-in-out"));show_chart(fig,width="stretch")
        f=clean_laps(laps);f=f[f.Driver.isin([d1,d2])].copy()
        if "LapTime" in f and "LapNumber" in f:
            f["Seconds"]=f.LapTime.map(lambda x:x.total_seconds() if hasattr(x,"total_seconds") else np.nan)
            fig=go.Figure()
            for d in [d1,d2]:
                g=f[f.Driver.eq(d)]
                for comp,sub in g.groupby("Compound",dropna=True): fig.add_trace(go.Scatter(x=sub.LapNumber,y=sub.Seconds,mode="markers",name=f"{d} · {comp}",marker=dict(color=COMPOUND_COLORS.get(str(comp).upper(),colors.get(d,"#aaa")),size=7)))
            fig.update_layout(template="apex",height=350,xaxis_title="Lap number",yaxis_title="Lap time (s)");show_chart(fig,width="stretch")
        fits_tbl=fits
        st.markdown("#### Degradation (s per lap)")
        st.caption("Positive slope = tyres getting slower. Fuel-corrected, approximate.")
        if session_name not in ["Race","Sprint"]: st.info("Degradation regression is shown for Race and Sprint sessions only.")
        elif fits_tbl.empty: st.info("Not enough clean laps (minimum six per stint) for a regression.")
        else:
            st.dataframe(fits_tbl,hide_index=True,width="stretch");insight(degradation_insight(fits_tbl))
            fig=go.Figure()
            clean=clean_laps(laps,[d1,d2]).copy()
            if "TyreLife" in clean and "LapTime" in clean:
                clean["_seconds"]=clean.LapTime.map(lambda x:x.total_seconds() if hasattr(x,"total_seconds") else np.nan)
                for (drv,compound),group in clean.groupby(["Driver","Compound"],dropna=True):
                    fig.add_trace(go.Scatter(x=group.TyreLife,y=group._seconds,mode="markers",marker=dict(size=6,color=colors.get(drv,"#aaa")),name=f"{drv} {compound} laps"))
            for _,r in fits_tbl.iterrows():
                x=np.linspace(1,20,40)
                fig.add_trace(go.Scatter(x=x,y=r.Intercept+r["Slope (s/lap)"]*x,mode="lines",line=dict(color=colors.get(r.Driver,"#fff"),dash="dash"),name=f"{r.Driver} {r.Compound} fit"))
            fig.update_layout(template="apex",height=300,xaxis_title="Tyre age (laps)",yaxis_title="Lap time (s)");show_chart(fig,width="stretch")
    with tyre_pit_tabs[1]:
        st.subheader("Pit stops")
        explain("OpenF1 pit rows provide lap number and lane duration. Compounds before/after are matched to the nearest lap stints when available.")
        rows=[]; raw_pits=data.get("pit_stops",pd.DataFrame())
        for drv in [d1,d2]:
            if not raw_pits.empty and "driver_number" in raw_pits:
                number=int(data.get("driver_numbers",{}).get(drv,0)); driver_pits=raw_pits[raw_pits.driver_number.eq(number)]
                for _,pit in driver_pits.iterrows():
                    lane= pd.to_numeric(pit.get("lane_duration",np.nan),errors="coerce")
                    if pd.notna(lane) and lane>180: continue
                    lapno=int(pit.get("lap_number",0)); before=laps[(laps.Driver.eq(drv))&(laps.LapNumber.eq(lapno-1))]; after=laps[(laps.Driver.eq(drv))&(laps.LapNumber.eq(lapno))]
                    rows.append({"Driver":drv,"Lap":lapno,"Compound before":str(before.Compound.iloc[0]) if not before.empty else "—","Compound after":str(after.Compound.iloc[0]) if not after.empty else "—","Lane duration (s)":pit.get("lane_duration",np.nan)})
            else:
                q=laps[laps.Driver.eq(drv)].sort_values("LapNumber")
                if {"Compound","LapNumber"}.issubset(q):
                    q=q.dropna(subset=["Compound"]);prev=None
                    for _,r in q.iterrows():
                        comp=str(r.Compound).upper()
                        if prev is not None and comp!=prev: rows.append({"Driver":drv,"Lap":int(r.LapNumber),"Compound before":prev,"Compound after":comp,"Lane duration (s)":np.nan})
                        prev=comp
        st.dataframe(pd.DataFrame(rows,columns=["Driver","Lap","Compound before","Compound after","Lane duration (s)"]),hide_index=True,width="stretch")
        if not rows: st.info("No compound-change pit stops were identified (qualifying usually has none).")

with tabs[2]:
    track_tabs=st.tabs(["Track map","Lap replay","Race replay"])
    with track_tabs[0]:
        st.subheader("Track map")
        explain("The circuit trace is shown in X/Y metres with equal aspect ratio and no axes. Speed is a continuous km/h scale; gear is discrete. Faster driver colours each distance sector by whose sector time was lower.")
        mode=st.radio("Colour by",["Speed","Gear","Faster driver"],horizontal=True)
        if t1.empty or "X" not in t1 or t2.empty or "X" not in t2: st.warning("Position data is missing for the selected laps.")
        elif mode=="Faster driver":
            wins,n=mini_sector_wins(t1,t2);st.metric("Driver 1 faster",f"{d1} faster in {n} of 25 sectors")
            fig=go.Figure()
            if not wins.empty and "Distance" in t1 and "Distance" in t2:
                for _,sector in wins.iterrows():
                    winner=int(sector.Winner)
                    if winner==0: continue
                    frame=t1 if winner==1 else t2; drv=d1 if winner==1 else d2; col=color1 if winner==1 else color2
                    seg=frame[(frame.Distance>=sector.Start)&(frame.Distance<=sector.End)]
                    if len(seg): fig.add_trace(go.Scatter(x=seg.X,y=seg.Y,mode="lines",line=dict(color=col,width=4),name=f"{drv} faster" if sector.Sector==1 else None,showlegend=sector.Sector==1))
            else:
                for frame,d,col in [(t1,d1,color1),(t2,d2,color2)]: fig.add_trace(go.Scatter(x=frame.X,y=frame.Y,mode="lines",line=dict(color=col,width=3),name=d))
            fig.update_layout(template="apex",height=600);fig.update_yaxes(scaleanchor="x",scaleratio=1,visible=False);fig.update_xaxes(visible=False);show_chart(fig,width="stretch")
        elif mode=="Speed":
            components.html(track_canvas_html(t1,color1,data.get("corners"),None,reduced,height=580),height=590,scrolling=False)
            st.caption("Circuit segments reveal progressively and use each sampled speed value for their heat colour.")
        else:
            frame=t1; channel="nGear" if "nGear" in t1 else "Gear"
            if channel not in frame: st.warning(f"{mode} channel is not present in position data.")
            else:
                fig=go.Figure(go.Scatter(x=frame.X,y=frame.Y,mode="markers",marker=dict(size=5,color=frame[channel],colorscale="Viridis",showscale=True,colorbar=dict(title="Gear")),name=d1))
                fig.update_layout(template="apex",height=600);fig.update_yaxes(scaleanchor="x",scaleratio=1,visible=False);fig.update_xaxes(visible=False);show_chart(fig,width="stretch")
    with track_tabs[1]:
        st.subheader("Lap replay")
        explain("Markers move through synchronized time-sampled X/Y positions. Replay Gap is Driver 2 distance minus Driver 1 distance. Convention: + = Driver 1 behind. Frames are capped to protect performance.")
        if t1.empty or t2.empty or not {"Time","X","Y"}.issubset(t1) or not {"Time","X","Y"}.issubset(t2): st.warning("Position-time telemetry is missing; replay cannot be built.")
        else:
            speed=st.selectbox("Playback speed",[0.5,1,2],index=1)
            frame_data=cached_replay(t1,t2,.2 if quick else .1,150 if quick else 600)
            if frame_data.empty: st.warning("Replay frames could not be interpolated.")
            else:
                idx=st.slider("Replay time index",0,len(frame_data)-1,0)
                r=frame_data.iloc[idx];fig=go.Figure()
                for frame,d,col,n in [(t1,d1,color1,"1"),(t2,d2,color2,"2")]:
                    fig.add_trace(go.Scatter(x=frame.X,y=frame.Y,mode="lines",line=dict(color="#68707c",width=1),showlegend=False))
                    trail=frame_data.iloc[max(0,idx-20):idx+1];fig.add_trace(go.Scatter(x=trail[f"X{n}"],y=trail[f"Y{n}"],mode="lines",line=dict(color=col,width=3),name=f"{d} trail"))
                    fig.add_trace(go.Scatter(x=[r[f"X{n}"]],y=[r[f"Y{n}"],],mode="markers+text",text=[d],textposition="top center",marker=dict(size=15,color=col),name=d))
                fig.update_layout(template="apex",height=540,title=f"t = {r.Time:.1f}s · {d1} {r.Speed1:.0f} km/h · {d2} {r.Speed2:.0f} km/h · gap {r.Gap:+.0f} m (+ = Driver 1 behind) · {speed:g}×")
                fig.update_yaxes(scaleanchor="x",scaleratio=1,visible=False);fig.update_xaxes(visible=False);show_chart(fig,width="stretch")
                st.caption("Use the time slider to scrub the replay. Playback speed is noted above; Streamlit's static chart renderer does not provide a reliable continuous play control.")
    with track_tabs[2]:
        st.subheader("Full race replay");explain("Simplified all-car replay samples available race position telemetry at the start of each recorded lap. It is intentionally capped to a small number of representative frames.")
        if session_name not in ["Race","Sprint"]: st.info("Full race replay is only available for Race or Sprint sessions.")
        else:
            st.warning("Simplified replay: interpolates the two selected cars only. Full-field telemetry download would be substantially heavier.")
            st.info("Use the Lap replay tab for the detailed synchronized fastest-lap replay.")

with tabs[3]:
    analysis_view=st.radio("Analysis section",['Multi-driver', 'Race pace', 'Qualifying vs race', 'Strategy simulator', 'Sector analysis', 'Weather', 'Championship', 'Session results'],horizontal=False,label_visibility="collapsed")
    if analysis_view=="Multi-driver":
        st.subheader("Multi-driver comparison");explain("Fastest lap time is listed in seconds. The overlay compares speed against distance for two to five chosen drivers.")
        chosen=more[:5]
        if len(chosen)<2: st.info("Choose at least two drivers in the sidebar.")
        else:
            result=[];fig=go.Figure()
            for d in chosen:
                row=best_lap(laps,d)
                if row is None: continue
                result.append({"Driver":d,"Fastest lap":fmt_laptime(row.LapTime),"Seconds":lap_sec(row.LapTime)})
            if result:
                df=pd.DataFrame(result);df["Time behind fastest (+ = slower) (s)"]=df.Seconds-df.Seconds.min();st.dataframe(df.drop(columns="Seconds").sort_values("Time behind fastest (+ = slower) (s)"),hide_index=True,width="stretch")
                if st.button("Load selected drivers' speed traces"):
                    for d in chosen:
                        try:
                            trace=cached_driver_telemetry(data,d)
                            if not trace.empty and "Speed" in trace: fig.add_trace(go.Scatter(x=trace.Distance,y=trace.Speed,name=d,line=dict(color=colors.get(d,"#fff"))))
                        except Exception as exc: st.warning(f"{d} telemetry unavailable: {openf1_error_text(exc) if DATA_SOURCE=='openf1' else exc}")
                    fig.update_layout(template="apex",height=400,xaxis_title="Distance (m)",yaxis_title="Speed (km/h)");show_chart(fig,width="stretch")
                insight(f"{df.loc[df.Seconds.idxmin(),'Driver']} has the fastest lap among the selected drivers at {df.Seconds.min():.3f} s.")
    elif analysis_view=="Race pace":
        st.subheader("Race pace");explain("Boxes summarize clean lap times per driver. The median pace gap table compares each driver's median with the quickest median.")
        if session_name not in ["Race","Sprint"]: st.info("Race pace analysis is intended for Race and Sprint sessions.")
        else:
            fig=sec_chart(laps,drivers);show_chart(fig,width="stretch")
            f=clean_laps(laps); f=f[f.Driver.isin(drivers)].copy()
            if "LapTime" in f:
                f["s"]=f.LapTime.map(lambda x:x.total_seconds() if hasattr(x,"total_seconds") else np.nan);med=f.groupby("Driver").s.agg(Median="median",Laps="count").reset_index();med["Time behind quickest median (+ = slower) (s)"]=med.Median-med.Median.min();st.dataframe(med.sort_values("Median"),hide_index=True,width="stretch")
                if not med.empty: insight(f"{med.loc[med.Median.idxmin(),'Driver']} has the lowest clean-lap median: {med.Median.min():.3f} s.")
    elif analysis_view=="Qualifying vs race":
        st.subheader("Qualifying vs race")
        explain("Bars compare each driver's qualifying best lap with the median of clean race laps. Separate sessions are loaded only when available.")
        if st.button("Load Qualifying vs Race data"):
            try:
                qdata=cached_session(int(year),str(race),"Qualifying") if session_name!="Qualifying" else data
                rdata=cached_session(int(year),str(race),"Race") if session_name!="Race" else data
                out=[]
                for d in [d1,d2]:
                    q=best_lap(qdata["laps"],d); rc=clean_laps(rdata["laps"],d)
                    qsec=lap_sec(q.LapTime) if q is not None else np.nan
                    rsec=rc.LapTime.map(lambda x:x.total_seconds() if hasattr(x,"total_seconds") else np.nan).median() if not rc.empty else np.nan
                    out.append({"Driver":d,"Qualifying best (s)":qsec,"Race clean median (s)":rsec})
                comp=pd.DataFrame(out);st.dataframe(comp,hide_index=True,width="stretch")
                fig=go.Figure()
                for c in ["Qualifying best (s)","Race clean median (s)"]:fig.add_trace(go.Bar(x=comp.Driver,y=comp[c],name=c))
                fig.update_layout(template="apex",barmode="group",height=360,yaxis_title="Seconds");show_chart(fig,width="stretch")
                if not comp.empty and comp[["Qualifying best (s)","Race clean median (s)"]].notna().all().all(): insight(f"{comp.iloc[0].Driver}: qualifying {comp.iloc[0]['Qualifying best (s)']:.3f} s; race clean median {comp.iloc[0]['Race clean median (s)']:.3f} s.")
            except Exception as exc: st.warning(f"One of the required sessions is unavailable: {openf1_error_text(exc) if DATA_SOURCE=='openf1' else exc}")
        else: st.info("Load the additional session tables when you want this comparison; this avoids fetching unused sessions on app startup.")
    elif analysis_view=="Strategy simulator":
        st.subheader("Strategy simulator");explain("Uses fitted tyre-age slopes to estimate lap-time sums for a one-stop and two-stop plan. This is a rough estimate, ignores traffic and safety cars, and assumes the selected compound slopes apply to each stint.")
        drv=st.selectbox("Simulation driver",[d1,d2]);pit1=st.slider("Pit lap 1",2,70,25);pit2=st.slider("Pit lap 2 (two-stop)",pit1+1,75,min(pit1+20,75));pitloss=st.number_input("Pit loss (seconds)",value=22.0,min_value=0.0,max_value=60.0)
        if fits.empty: st.info("Regression slopes unavailable; collect at least six clean laps per stint.")
        else:
            maxlap=pd.to_numeric(laps.loc[laps.Driver.eq(drv),"LapNumber"],errors="coerce").max();maxlap=int(maxlap) if pd.notna(maxlap) else 0
            options=sorted(fits.loc[fits.Driver.eq(drv),"Compound"].unique()) or sorted(fits.Compound.unique());cA=st.selectbox("Compound A",options);cB=st.selectbox("Compound B",options,index=min(1,len(options)-1));
            def est(plan):
                total=0.
                for i,(start,end,compound) in enumerate(plan):
                    row=fits[(fits.Driver.eq(drv))&(fits.Compound.eq(compound))].iloc[0]; ages=np.arange(1,end-start+2);total+=float(np.sum(row.Intercept+row["Slope (s/lap)"]*ages))
                return total+pitloss*(len(plan)-1)
            if maxlap>1:
                one_stop=est([(1,pit1,cA),(pit1+1,maxlap,cB)]);two_stop=est([(1,pit1,cA),(pit1+1,pit2,cB),(pit2+1,maxlap,cA)]) if pit2<maxlap else np.nan
                st.metric("One-stop estimate",f"{one_stop:.1f} s");st.metric("Two-stop estimate",f"{two_stop:.1f} s" if np.isfinite(two_stop) else "Pit lap beyond race distance")
                st.warning("Rough estimate, ignores traffic and safety cars. Fuel correction and degradation slope are approximate.")
    elif analysis_view=="Sector analysis":
        st.subheader("Sector analysis");explain("Best sector times use the minimum available sector value per driver. The theoretical best lap sums each driver's best sectors; it is not an actual lap.")
        records=[]
        for d in drivers:
            q=laps[laps.Driver.eq(d)]; row={"Driver":d}
            for col in ["Sector1Time","Sector2Time","Sector3Time"]:
                vals=q[col].dropna() if col in q else []
                row[col.replace("Time","")]=min((v.total_seconds() if hasattr(v,"total_seconds") else float(v) for v in vals),default=np.nan)
            row["Theoretical best"] = sum(row[k] for k in ["Sector1","Sector2","Sector3"]) if all(pd.notna(row[k]) for k in ["Sector1","Sector2","Sector3"]) else np.nan
            records.append(row)
        sf=pd.DataFrame(records);st.dataframe(sf,hide_index=True,width="stretch")
        if not sf.empty:
            fig=go.Figure()
            for c in ["Sector1","Sector2","Sector3"]:fig.add_trace(go.Bar(x=sf.Driver,y=sf[c],name=c))
            fig.update_layout(template="apex",barmode="group",height=400,yaxis_title="Best sector time (s)");show_chart(fig,width="stretch")
            win=sf.dropna(subset=["Theoretical best"])
            if not win.empty:insight(f"{win.loc[win['Theoretical best'].idxmin(),'Driver']} has the lowest theoretical best lap: {win['Theoretical best'].min():.3f} s.")
    elif analysis_view=="Weather":
        st.subheader("Weather timeline");explain("Track and air temperatures show changing grip and tyre-energy conditions; rain changes available grip. OpenF1 weather is sampled about once per minute.")
        weather_key=f"weather_{data.get('session_key',data.get('event',year))}"
        if weather_key not in st.session_state:
            if st.button("Load weather timeline"):
                try: st.session_state[weather_key]=cached_weather(data)
                except Exception as exc: st.warning(f"Weather could not be loaded: {exc}")
        weather=st.session_state.get(weather_key,pd.DataFrame())
        if weather.empty: st.info("Weather has not been loaded yet, or is unavailable for this session.")
        else:
            weather=weather.copy(); weather["Time"]=pd.to_datetime(weather.get("date"),utc=True,errors="coerce")
            fig=go.Figure()
            for c,label in [("track_temperature","Track temperature"),("air_temperature","Air temperature")]:
                if c in weather:fig.add_trace(go.Scatter(x=weather.Time,y=weather[c],name=label,mode="lines"))
            if "rainfall" in weather:fig.add_trace(go.Scatter(x=weather.Time,y=weather.rainfall.astype(float),name="Rain",yaxis="y2",fill="tozeroy"))
            fig.update_layout(template="apex",height=350,yaxis_title="Temperature (°C)",yaxis2=dict(overlaying="y",side="right",title="Rain"));show_chart(fig,width="stretch")
            insight("Weather trace is derived from the recorded session timeline; temperature can influence grip and tyre operating range.")
    elif analysis_view=="Championship":
        st.subheader("Championship standings")
        explain("OpenF1 publishes championship drivers and teams standings for Race sessions. Standings are loaded only when requested.")
        if session_name!="Race": st.info("OpenF1 standings are available from a Race session only.")
        elif st.button("Load championship standings"):
            try:
                standings=cached_championship(int(data.get("session_key",0)),int(year))
                if standings["drivers"].empty and standings["teams"].empty: st.info("No championship standings were returned for this session.")
                else:
                    st.markdown("**Drivers**");st.dataframe(standings["drivers"],hide_index=True,width="stretch")
                    st.markdown("**Teams**");st.dataframe(standings["teams"],hide_index=True,width="stretch")
            except Exception as exc: st.warning(f"Championship data unavailable: {exc}")
    elif analysis_view=="Session results":
        st.subheader("Session results")
        explain("Grid and finishing positions come from the session classification; gained/lost is grid position minus finish position. Fastest lap is reported where present.")
        records=[]
        for d in drivers:
            q=laps[laps.Driver.eq(d)]; row=q.iloc[0] if not q.empty else {}
            grid=row.get("GridPosition",np.nan) if hasattr(row,"get") else np.nan
            finish=row.get("Position",np.nan) if hasattr(row,"get") else np.nan
            fast=q.LapTime.min() if not q.empty and "LapTime" in q else pd.NaT
            records.append({"Driver":d,"Grid":grid,"Finish":finish,"Positions gained (+)":grid-finish if pd.notna(grid) and pd.notna(finish) else np.nan,"Fastest lap":fmt_laptime(fast) if pd.notna(fast) else "—"})
        st.dataframe(pd.DataFrame(records),hide_index=True,width="stretch")

with tabs[4]:
    st.subheader("Lap story")
    explain("A short sequence built from loaded telemetry: lap start, strongest braking sample, delta endpoint and result. Use Previous/Next to step through the story.")
    story=[]
    story.append(("Start / launch",f"{d1} fastest lap: {fmt_laptime(one.LapTime)}; {d2}: {fmt_laptime(two.LapTime)}."))
    story.append(("Biggest braking zone",braking_insight(t1,d1)))
    story.append(("Where time went",delta_insight(delta,d1,d2)))
    story.append(("Final result",f"The fastest-lap gap is {official_gap:+.3f} s (Driver 1 minus Driver 2; + = Driver 1 behind)."))
    if not data.get("corners",pd.DataFrame()).empty: story.insert(2,("Corner reference",f"Circuit information returned {len(data['corners'])} annotated corners."))
    story=story[:5]; step=st.session_state.get("story_step",0)
    prev,nextc=st.columns(2)
    if prev.button("← Previous",disabled=step==0): st.session_state.story_step=step-1;st.rerun()
    if nextc.button("Next →",disabled=step>=len(story)-1): st.session_state.story_step=step+1;st.rerun()
    st.markdown(f"### {step+1:02d} / {len(story)} · {story[step][0]}");st.write(story[step][1])
    if not t1.empty and {"Distance","X","Y"}.issubset(t1.columns):
        targets=[float(t1.Distance.min()),float(t1.loc[t1.Brake.astype(float)>0,"Distance"].max()) if "Brake" in t1 and (t1.Brake.astype(float)>0).any() else float(t1.Distance.median()),float(delta.loc[delta.Delta.abs().idxmax(),"Distance"]) if not delta.empty else float(t1.Distance.median()),float(data["corners"].Distance.iloc[0]) if not data.get("corners",pd.DataFrame()).empty and "Distance" in data["corners"] else float(t1.Distance.median()),float(t1.Distance.max())]
        target=targets[min(step,len(targets)-1)]
        components.html(track_canvas_html(t1,color1,data.get("corners"),target,reduced,height=260),height=270,scrolling=False)

st.caption("Apex is an unofficial fan-made project and is not affiliated with, endorsed by, or associated with Formula 1, Formula One Management, or the FIA.")
