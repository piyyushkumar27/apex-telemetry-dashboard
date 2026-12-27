"""Statistical, data-derived findings for qualifying, tyre degradation and strategy.

All times are seconds. Positive qualifying contribution means Driver 1 lost time.
Fuel correction adds 0.030 s per tyre-age lap to remove the approximate fuel-mass
benefit from observed lap times. This is an explicit modelling assumption, not a
measured fuel load. See README for phase thresholds and model limitations.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import sqrt
from typing import Any, Iterable
import re
import numpy as np
import pandas as pd

FUEL_BURN_BENEFIT_S_PER_LAP = 0.030
MIN_STINT_LAPS = 12
MIN_STINTS_PER_GROUP = 3
MIN_RACES_FOR_CONCLUSIVE_AGREEMENT = 8
BOOTSTRAP_REPS = 2000
PHASE_THRESHOLDS = {
    "brake_active": "Brake > 0, OR throttle <= 10% and longitudinal acceleration <= -1.5 km/h/s",
    "acceleration": "throttle >= 70% and longitudinal acceleration >= +1.5 km/h/s",
    "cornering": "remaining samples with finite channels; unknown if the needed channels are absent",
}

# Two-sided 95% Student-t critical values for df 1..30; normal approximation afterwards.
_T975 = [0,12.706,4.303,3.182,2.776,2.571,2.447,2.365,2.306,2.262,2.228,2.201,2.179,2.160,2.145,2.131,2.120,2.110,2.101,2.093,2.086,2.080,2.074,2.069,2.064,2.060,2.056,2.052,2.048,2.045,2.042]

def _seconds(v: Any) -> float:
    if v is None: return float("nan")
    if hasattr(v, "total_seconds"):
        try: return float(v.total_seconds())
        except Exception: return float("nan")
    try: return float(v)
    except (TypeError, ValueError): return float("nan")

def _frame_seconds(frame: pd.DataFrame) -> np.ndarray:
    for col in ("SessionTime", "Time", "Date"):
        if col not in frame: continue
        values=frame[col]
        if pd.api.types.is_timedelta64_dtype(values):
            out=values.dt.total_seconds().to_numpy(float)
        elif pd.api.types.is_datetime64_any_dtype(values):
            ns=pd.to_datetime(values,utc=True,errors="coerce").astype("int64").to_numpy(float)
            out=(ns-ns[0])/1e9 if len(ns) else ns
        else:
            parsed=pd.to_timedelta(values,errors="coerce")
            if parsed.notna().sum()>=2: out=parsed.dt.total_seconds().to_numpy(float)
            else: out=pd.to_numeric(values,errors="coerce").to_numpy(float)
        if np.isfinite(out).sum()>=2: return out
    return np.full(len(frame),np.nan)

def _clean_trace(frame: pd.DataFrame) -> tuple[np.ndarray,np.ndarray,dict[str,np.ndarray]]:
    if frame is None or frame.empty or "Distance" not in frame:
        return np.array([]),np.array([]),{}
    f=frame.copy();dist=pd.to_numeric(f["Distance"],errors="coerce").to_numpy(float);times=_frame_seconds(f)
    channels={}
    for key,candidates in {"speed":("Speed","speed"),"throttle":("Throttle","throttle"),"brake":("Brake","brake")}.items():
        col=next((c for c in candidates if c in f),None)
        if col: channels[key]=pd.to_numeric(f[col],errors="coerce").to_numpy(float)
    mask=np.isfinite(dist)&np.isfinite(times)
    dist,times=dist[mask],times[mask]
    channels={k:v[mask] for k,v in channels.items()}
    if len(dist)<2:return np.array([]),np.array([]),{}
    order=np.argsort(dist,kind="stable");dist,times=dist[order],times[order]
    channels={k:v[order] for k,v in channels.items()}
    keep=np.r_[True,np.diff(dist)>1e-8]
    dist,times=dist[keep],times[keep];channels={k:v[keep] for k,v in channels.items()}
    return dist,times,channels

def _phase_labels(times: np.ndarray, channels: dict[str,np.ndarray]) -> np.ndarray:
    n=len(times);labels=np.full(n,"unknown",dtype=object)
    speed=channels.get("speed");throttle=channels.get("throttle");brake=channels.get("brake")
    if speed is None and throttle is None and brake is None:return labels
    accel=np.full(n,np.nan)
    if speed is not None and n>1:
        dt=np.gradient(times);dv=np.gradient(speed)
        valid=np.isfinite(dt)&(dt>1e-4)&np.isfinite(dv);accel[valid]=dv[valid]/dt[valid]
    has_brake=brake is not None
    active_brake=(brake>0) if has_brake else np.zeros(n,dtype=bool)
    low_throttle=(throttle<=10) if throttle is not None else np.zeros(n,dtype=bool)
    braking=active_brake|(low_throttle&(accel<=-1.5))
    accelerating=(throttle>=70)&(accel>=1.5) if throttle is not None else np.zeros(n,dtype=bool)
    finite=np.zeros(n,dtype=bool)
    for x in (speed,throttle,brake):
        if x is not None: finite|=np.isfinite(x)
    labels[finite]="cornering"
    labels[finite&accelerating]="acceleration"
    labels[finite&braking]="braking"
    return labels

def qualifying_attribution(frame1: pd.DataFrame, frame2: pd.DataFrame, official_gap_s: float,
                           corners: pd.DataFrame | list[dict] | None=None, *, segments: int=25,
                           driver1: str="Driver 1", driver2: str="Driver 2", _sensitivity:bool=True) -> dict[str,Any]:
    """Distance-bin time loss and phase attribution; residual is never forced to zero."""
    d1,t1,c1=_clean_trace(frame1);d2,t2,c2=_clean_trace(frame2)
    if min(len(d1),len(d2))<2:
        return {"available":False,"reason":"Both drivers need at least two time-and-distance telemetry samples.","sample_laps":{"driver1":1,"driver2":1},"official_gap_s":official_gap_s,"residual_s":None,"segments":[],"phases":[]}
    # OpenF1 distance is integrated from each driver's own sampled speed trace.
    # Rescale each full-lap cumulative distance to the shared [0,1] lap fraction,
    # rather than intersecting raw distances that can drift between drivers.
    raw_ranges=(float(d1.max()-d1.min()),float(d2.max()-d2.min()))
    if min(raw_ranges)<=0:return {"available":False,"reason":"A telemetry trace has no positive cumulative-distance range.","segments":[],"phases":[]}
    d1=(d1-d1.min())/raw_ranges[0];d2=(d2-d2.min())/raw_ranges[1]
    t1=t1-t1[0];t2=t2-t2[0]
    lo=0.0;hi=1.0
    if hi<=lo:
        return {"available":False,"reason":"The two telemetry traces have no common distance interval.","sample_laps":{"driver1":1,"driver2":1},"official_gap_s":official_gap_s,"residual_s":None,"segments":[],"phases":[]}
    corner_frame=pd.DataFrame(corners) if corners is not None and not isinstance(corners,pd.DataFrame) else corners
    corner_col=next((c for c in ("Distance","distance") if corner_frame is not None and c in corner_frame),None)
    boundaries=[];method="equal-distance mini-sectors"
    if corner_col and not corner_frame.empty:
        vals=pd.to_numeric(corner_frame[corner_col],errors="coerce").dropna().to_numpy(float)/raw_ranges[0]
        boundaries=sorted({lo,hi,*[float(x) for x in vals if lo<x<hi]})
        if len(boundaries)>2:method="available circuit-corner distances"
    if len(boundaries)<3:
        boundaries=np.linspace(lo,hi,max(2,int(segments))+1).tolist()
    # Compare phases by pooling labels from both drivers in each distance band.
    p1=_phase_labels(t1,c1);p2=_phase_labels(t2,c2)
    out=[];phase_sums=defaultdict(float);cum=0.0
    for i,(a,b) in enumerate(zip(boundaries[:-1],boundaries[1:]),1):
        t1a,t1b=np.interp([a,b],d1,t1);t2a,t2b=np.interp([a,b],d2,t2)
        delta=float((t1b-t1a)-(t2b-t2a));cum+=delta
        labels=[]
        for dist,ph in ((d1,p1),(d2,p2)):
            m=(dist>=a)&(dist<=b);labels.extend(x for x in ph[m] if x!="unknown")
        phase=Counter(labels).most_common(1)[0][0] if labels else "unknown"
        phase_sums[phase]+=delta
        out.append({"segment":i,"start_m":round(a,1),"end_m":round(b,1),"delta_s":delta,"cumulative_s":cum,"phase":phase})
    contribution=float(sum(x["delta_s"] for x in out));residual=float(official_gap_s-contribution)
    phases=[{"phase":p,"delta_s":float(v),"absolute_contribution_s":abs(float(v))} for p,v in phase_sums.items()]
    phases.sort(key=lambda x:x["absolute_contribution_s"],reverse=True)
    total_abs=sum(x["absolute_contribution_s"] for x in phases)
    for x in phases:
        x["share_of_absolute_segment_gap_pct"]=100*x["absolute_contribution_s"]/total_abs if total_abs else None
        x["share_of_net_signed_gap_pct"]=100*x["delta_s"]/contribution if abs(contribution)>1e-12 else None
    largest=phases[0]["phase"] if phases else None
    result={"available":True,"driver1":driver1,"driver2":driver2,"convention":"positive = Driver 1 lost time to Driver 2","official_gap_s":float(official_gap_s),"segment_gap_s":contribution,"residual_s":residual,"segments":out,"phases":phases,"largest_phase":largest,"method":method,"sample_laps":{"driver1":1,"driver2":1},"telemetry_samples":{"driver1":int(len(d1)),"driver2":int(len(d2))},"phase_thresholds":dict(PHASE_THRESHOLDS),"alignment":"each driver's cumulative distance rescaled independently to the shared normalized lap fraction [0,1]"}
    if _sensitivity:
        checks=[]
        for count in (15,25,40):
            check=qualifying_attribution(frame1,frame2,official_gap_s,None,segments=count,driver1=driver1,driver2=driver2,_sensitivity=False)
            checks.append({"segments":count,"available":check.get("available"),"largest_phase":check.get("largest_phase"),"net_gap_s":check.get("segment_gap_s"),"phase_shares":check.get("phases",[])})
        result["sensitivity"]={"segment_counts":checks,"stable":len({x.get("largest_phase") for x in checks if x.get("available")})<=1,"interpretation":"phase stability means the largest absolute phase remains the same at 15, 25 and 40 bins; phase shares may still vary with binning."}
    return result

def _lap_seconds(series: pd.Series) -> pd.Series:
    return series.map(_seconds).astype(float)

def _clean_laps(laps: pd.DataFrame) -> tuple[pd.DataFrame,dict[str,int]]:
    if laps is None or laps.empty:return pd.DataFrame(),{"total":0,"used":0,"excluded":0}
    f=laps.copy();total=len(f);excluded=Counter();mask=pd.Series(True,index=f.index)
    def reject(col:str, condition:pd.Series, reason:str):
        nonlocal mask
        hit=mask&condition.fillna(False);excluded[reason]+=int(hit.sum());mask &= ~condition.fillna(False)
    sec=_lap_seconds(f["LapTime"]) if "LapTime" in f else pd.Series(np.nan,index=f.index)
    reject("LapTime",~np.isfinite(sec),"missing/invalid lap time")
    for col,reason in (("IsAccurate","not accurate"),("Deleted","deleted"),("IsPitOutLap","pit-out lap")):
        if col in f:
            vals=f[col].fillna(False).astype(bool)
            reject(col,~vals if col=="IsAccurate" else vals,reason)
    for col,reason in (("PitInTime","pit-in lap"),("PitOutTime","pit-out lap")):
        if col in f:reject(col,f[col].notna(),reason)
    if "TrackStatus" in f:
        sc=f.TrackStatus.astype(str).str.contains(r"[4567]",regex=True,na=False)
        reject("TrackStatus",sc,"safety-car/red-flag status")
    age=pd.to_numeric(f["TyreLife"],errors="coerce") if "TyreLife" in f else pd.Series(np.nan,index=f.index)
    reject("TyreLife",~np.isfinite(age),"missing tyre age")
    comp=f["Compound"].astype(str).str.upper() if "Compound" in f else pd.Series("UNKNOWN",index=f.index)
    reject("Compound",comp.isin(["NAN","NONE","UNKNOWN",""]),"missing compound")
    f=f.loc[mask].copy();f["_seconds"]=_lap_seconds(f["LapTime"]);f["_age"]=pd.to_numeric(f["TyreLife"],errors="coerce");f["_compound"]=f["Compound"].astype(str).str.upper()
    if "Driver" in f:
        med=f.groupby("Driver")["_seconds"].transform("median")
    else:med=pd.Series(f["_seconds"].median(),index=f.index)
    outlier=f["_seconds"]>med*1.07;excluded["more than 7% slower than driver median"]+=int(outlier.sum());f=f.loc[~outlier].copy()
    excluded["total"]=total;excluded["used"]=len(f);excluded["excluded"]=total-len(f)
    return f,dict(excluded)

def _tcrit(df:int)->float:
    return _T975[df] if 1<=df<len(_T975) else 1.96

def _fit_stints(laps: pd.DataFrame, drivers: dict[str,dict]|None=None, *, min_laps:int=MIN_STINT_LAPS, fuel_burn_benefit_s_per_lap:float=FUEL_BURN_BENEFIT_S_PER_LAP) -> tuple[list[dict],dict[str,int]]:
    f,counts=_clean_laps(laps)
    if f.empty:return [],counts
    if "Stint" not in f:
        sort=[x for x in ("Driver","LapNumber") if x in f]
        f=f.sort_values(sort).copy()
        if "Driver" in f:f["Stint"]=f.groupby("Driver")["_compound"].transform(lambda s:s.ne(s.shift()).cumsum())
        else:f["Stint"]=f["_compound"].ne(f["_compound"].shift()).cumsum()
    group_cols=["Driver","Stint"] if "Driver" in f else ["Stint"]
    rows=[]
    for key,g in f.groupby(group_cols,dropna=True,sort=False):
        if not isinstance(key,tuple):key=(key,)
        driver=str(key[0]) if "Driver" in f else "Unknown"
        stint=key[-1]
        x=g["_age"].to_numpy(float);y=g["_seconds"].to_numpy(float)+(x-x.min())*fuel_burn_benefit_s_per_lap
        valid=np.isfinite(x)&np.isfinite(y);x,y=x[valid],y[valid];n=len(x)
        if n<min_laps or len(np.unique(x))<3:continue
        xbar=float(x.mean());ybar=float(y.mean());sxx=float(np.sum((x-xbar)**2))
        if sxx<=0:continue
        slope=float(np.sum((x-xbar)*(y-ybar))/sxx);intercept=ybar-slope*xbar;res=y-(intercept+slope*x)
        sse=float(np.sum(res**2));mse=sse/(n-2);se=sqrt(max(0,mse/sxx));crit=_tcrit(n-2)
        sst=float(np.sum((y-ybar)**2));r2=1-sse/sst if sst>0 else 1.0
        team=(drivers or {}).get(driver,{}).get("team")
        rows.append({"driver":driver,"team":team or "Unknown","stint":int(stint) if isinstance(stint,(int,np.integer,float)) and np.isfinite(stint) else str(stint),"compound":str(g["_compound"].iloc[0]),"laps":n,"slope_s_per_lap":slope,"standard_error":se,"ci95_low":slope-crit*se,"ci95_high":slope+crit*se,"r_squared":float(r2),"intercept":intercept,"confounded_negative_slope":bool(slope<0),"slope_interpretation":"likely confounded by track evolution, fuel and pace management" if slope<0 else "positive slope retained as candidate degradation"})
    groups=f.groupby(group_cols,dropna=True,sort=False)
    counts["eligible_stints"]=len(rows)
    counts["stints_excluded_too_few_laps"]=sum(1 for _,g in groups if len(g)<min_laps)
    counts["stints_excluded_insufficient_age_range"]=sum(1 for _,g in groups if len(g)>=min_laps and g["_age"].nunique()<3)
    return rows,counts

def _bootstrap_diff(a:Iterable[float],b:Iterable[float],*,seed:int=20261221,reps:int=BOOTSTRAP_REPS)->dict[str,Any]:
    aa=np.asarray(list(a),float);bb=np.asarray(list(b),float)
    if min(len(aa),len(bb))<MIN_STINTS_PER_GROUP:
        return {"available":False,"reason":f"Need at least {MIN_STINTS_PER_GROUP} eligible stints in each group; observed {len(aa)} and {len(bb)}.","n_a":len(aa),"n_b":len(bb),"ci95_low":None,"ci95_high":None,"difference":None,"statistically_meaningful":False,"takeaway":"no clear difference (insufficient independent stints)"}
    rng=np.random.default_rng(seed);point=float(aa.mean()-bb.mean());samples=np.empty(reps)
    for i in range(reps):samples[i]=rng.choice(aa,len(aa),replace=True).mean()-rng.choice(bb,len(bb),replace=True).mean()
    lo,hi=np.quantile(samples,[.025,.975]);meaningful=not (lo<=0<=hi)
    return {"available":True,"difference":point,"ci95_low":float(lo),"ci95_high":float(hi),"n_a":len(aa),"n_b":len(bb),"bootstrap_replicates":reps,"statistically_meaningful":bool(meaningful),"takeaway":f"difference is supported by this bootstrap sample" if meaningful else "no clear difference (95% bootstrap interval includes zero)"}

def _track_evolution_control(laps:pd.DataFrame)->dict[str,Any]:
    """Pooled lap-level OLS with tyre age and race lap number plus driver/compound FE."""
    clean,counts=_clean_laps(laps)
    if clean.empty or "LapNumber" not in clean:
        return {"available":False,"reason":"LapNumber is unavailable; track-evolution control cannot be fitted."}
    work=clean.copy();work["_lapno"]=pd.to_numeric(work.LapNumber,errors="coerce")
    work=work.dropna(subset=["_lapno","_age","_seconds"])
    if len(work)<8:return {"available":False,"reason":f"Only {len(work)} clean laps; at least 8 are required for a controlled fit."}
    # Use recorded time directly plus age-based correction; nuisance dummies absorb
    # stable driver and compound pace offsets. LapNumber is the track-evolution proxy.
    y=work["_seconds"].to_numpy(float)+work["_age"].to_numpy(float)*FUEL_BURN_BENEFIT_S_PER_LAP
    cols=[np.ones(len(work)),work["_age"].to_numpy(float),work["_lapno"].to_numpy(float)]
    names=["intercept","tyre_age","lap_number"]
    for col,prefix in (("Driver","driver"),("_compound","compound")):
        if col in work:
            cats=sorted(work[col].astype(str).unique())
            for c in cats[1:]:cols.append(work[col].astype(str).eq(c).to_numpy(float));names.append(f"{prefix}:{c}")
    X=np.column_stack(cols);beta,_,rank,_=np.linalg.lstsq(X,y,rcond=None)
    if rank<X.shape[1]:return {"available":False,"reason":"Tyre age and lap number are not separately identifiable in this sample (rank-deficient design).","lap_count":int(len(y)),"design_rank":int(rank),"design_columns":int(X.shape[1])}
    resid=y-X@beta;df=len(y)-X.shape[1];mse=float(resid@resid/df) if df>0 else float("nan")
    cov=mse*np.linalg.inv(X.T@X);se=float(np.sqrt(max(0,cov[1,1])));crit=_tcrit(df)
    sst=float(np.sum((y-y.mean())**2));r2=1-float(resid@resid)/sst if sst>0 else 1.0
    return {"available":True,"method":"pooled OLS with tyre age + global lap number, driver and compound fixed effects; fuel correction held at 0.030 s/age-lap","lap_count":int(len(y)),"design_rank":int(rank),"tyre_age_slope_s_per_lap":float(beta[1]),"standard_error":se,"ci95_low":float(beta[1]-crit*se),"ci95_high":float(beta[1]+crit*se),"lap_number_slope_s_per_lap":float(beta[2]),"r_squared":r2,"interpretation":"lap number is a coarse track-evolution proxy; control estimate is associational, not causal"}

def tyre_degradation(laps:pd.DataFrame,drivers:dict[str,dict]|None=None,*,driver1:str|None=None,driver2:str|None=None)->dict[str,Any]:
    fits,exclusions=_fit_stints(laps,drivers)
    candidate_fits=[r for r in fits if not r.get("confounded_negative_slope")]
    comps=defaultdict(list);teams=defaultdict(list)
    for row in candidate_fits:
        comps[row["compound"]].append(row["slope_s_per_lap"]);teams[row["team"]].append(row["slope_s_per_lap"])
    comp_summary=[]
    for compound,rows in sorted(((k,[r for r in candidate_fits if r["compound"]==k]) for k in comps),key=lambda x:-len(x[1])):
        comp_summary.append({"compound":compound,"eligible_stints":len(rows),"eligible_laps":sum(r["laps"] for r in rows),"mean_slope_s_per_lap":float(np.mean(comps[compound])) if len(rows)>=MIN_STINTS_PER_GROUP else None,"conclusive_minimum_stints":MIN_STINTS_PER_GROUP,"conclusive":len(rows)>=MIN_STINTS_PER_GROUP})
    def compare_groups(bycompound):
        eligible=sorted((k for k,v in bycompound.items() if len(v)>=MIN_STINTS_PER_GROUP),key=lambda k:-len(bycompound[k]))
        if len(eligible)<2:return {"available":False,"reason":f"Need two compounds with at least {MIN_STINTS_PER_GROUP} non-negative-slope eligible stints each.","takeaway":"no clear difference (insufficient independent stints)"}
        a,b=eligible[:2];return {"group_a":a,"group_b":b,**_bootstrap_diff(bycompound[a],bycompound[b],seed=305)}
    comp_comparison=compare_groups(comps)
    team_comparison={"available":False,"reason":"Team comparison needs 3 eligible non-negative-slope stints per team.","takeaway":"no clear difference (insufficient independent stints)"}
    if driver1 and driver2:
        team1=(drivers or {}).get(driver1,{}).get("team","Unknown");team2=(drivers or {}).get(driver2,{}).get("team","Unknown")
        a=[r["slope_s_per_lap"] for r in candidate_fits if r["team"]==team1];b=[r["slope_s_per_lap"] for r in candidate_fits if r["team"]==team2]
        team_comparison={"team_a":team1,"team_b":team2,**_bootstrap_diff(a,b,seed=306)}
    fuel_sensitivity=[]
    for correction in (.02,.03,.04,.06):
        sens,_=_fit_stints(laps,drivers,fuel_burn_benefit_s_per_lap=correction)
        groups=defaultdict(list)
        for fit in sens:
            if not fit["confounded_negative_slope"]:groups[fit["compound"]].append(fit["slope_s_per_lap"])
        cmp=compare_groups(groups)
        # Same sweep, same fits: surface the per-stint slopes so the UI can show
        # how far each estimate moves with the fuel assumption. Read-only view of
        # values already computed above; no extra fitting or thresholds.
        fuel_sensitivity.append({"fuel_burn_benefit_s_per_lap":correction,"comparison":cmp,
            "stints":[{"driver":fit["driver"],"stint":fit["stint"],"compound":fit["compound"],"laps":fit["laps"],
                       "slope_s_per_lap":fit["slope_s_per_lap"],"ci95_low":fit["ci95_low"],"ci95_high":fit["ci95_high"],
                       "confounded_negative_slope":fit["confounded_negative_slope"]} for fit in sens]})
    control=_track_evolution_control(laps)
    return {"available":bool(fits),"method":"OLS per driver/stint, 12 clean-lap minimum, t-based 95% slope CI; negative estimates tagged likely confounded and excluded from degradation comparisons; stint-level percentile bootstrap (2,000 resamples).","fuel_burn_benefit_s_per_lap":FUEL_BURN_BENEFIT_S_PER_LAP,"fuel_sensitivity":fuel_sensitivity,"track_evolution_control":control,"minimum_laps_per_stint":MIN_STINT_LAPS,"stints":fits,"candidate_degradation_stints":len(candidate_fits),"negative_slope_stints":[r for r in fits if r["confounded_negative_slope"]],"compounds":comp_summary,"compound_comparison":comp_comparison,"team_comparison":team_comparison,"excluded":exclusions,"sample_laps_used":sum(r["laps"] for r in candidate_fits),"minimum_conclusive_group_stints":MIN_STINTS_PER_GROUP}

def _race_laps_and_ages(laps:pd.DataFrame,compound_rates:dict[str,float],race_laps:int,pit_loss_s:float)->dict[str,Any]:
    if race_laps<3 or not compound_rates:return {"available":False,"reason":"Race length or training degradation rates are unavailable."}
    # Use the lowest non-negative fitted rate as an optimistic tyre-wear assumption;
    # baseline pace differences between compounds are not identifiable from slopes alone.
    best_compound=min(compound_rates,key=lambda k:max(0.0,compound_rates[k]));rate=max(0.0,float(compound_rates[best_compound]))
    def total(stops:int,windows:tuple[int,...])->float:
        sizes=np.diff((0,*windows,race_laps)).astype(int)
        wear=sum(rate*(n*(n-1)/2) for n in sizes)
        return float(wear+stops*pit_loss_s)
    plans={}
    for stops in (1,2):
        best=(float("inf"),())
        # Exhaustive deterministic search; enforce >=5 laps per stint.
        for a in range(5,race_laps-4):
            if stops==1:
                score=total(1,(a,))
                if score<best[0]:best=(score,(a,))
            else:
                for b in range(a+5,race_laps-4):
                    if race_laps-b<5:continue
                    score=total(2,(a,b))
                    if score<best[0]:best=(score,(a,b))
        plans[f"{stops}_stop"]={"stops":stops,"pit_laps":list(best[1]),"relative_time_s":best[0],"selected_compound":best_compound,"rate_s_per_lap":rate}
    preferred=min(plans,key=lambda k:plans[k]["relative_time_s"])
    return {"available":True,"race_laps":race_laps,"pit_loss_s_per_stop":pit_loss_s,"plans":plans,"preferred":preferred,"assumption":"compound baseline pace is assumed equal; use lowest non-negative training-set degradation slope, reset tyre age at each stop, and add fixed pit loss. Output is relative time, not absolute race time."}

def _observed_strategy(laps:pd.DataFrame)->dict[str,Any]:
    if laps is None or laps.empty or "Driver" not in laps or "LapNumber" not in laps:return {"available":False}
    out=laps.copy();
    if "Stint" not in out:return {"available":False}
    per=out.dropna(subset=["Stint"]).groupby("Driver")["Stint"].nunique().astype(int)
    stops={str(d):max(0,int(n)-1) for d,n in per.items() if n>=1}
    winner=None
    if "Position" in out:
        p=pd.to_numeric(out.Position,errors="coerce");valid=out.loc[p.eq(p.min())&p.notna()]
        if not valid.empty:winner=str(valid.Driver.iloc[0])
    winner_stops=stops.get(winner) if winner else None
    mode,count=Counter(stops.values()).most_common(1)[0] if stops else (None,0)
    return {"available":bool(stops),"stops_by_driver":stops,"winner":winner,"winner_stops":winner_stops,"modal_field_stops":mode,"modal_field_count":count,"field_sample_size":len(stops)}

def classify_race_conditions(race:dict[str,Any])->dict[str,Any]:
    """Derive status/weather tags from observed lap status, control messages and weather rows."""
    laps=race.get("laps",pd.DataFrame());status_values=[]
    if laps is not None and not laps.empty and "TrackStatus" in laps:
        for value in laps.TrackStatus.dropna().astype(str):status_values.extend(int(x) for x in re.findall(r"[1-7]",value))
    control=race.get("race_control",pd.DataFrame());messages=[]
    if isinstance(control,pd.DataFrame) and not control.empty:
        for c in ("message","Message","flag","Flag"):
            if c in control:messages.extend(control[c].dropna().astype(str).tolist())
    msg=" ".join(messages).casefold()
    red=5 in status_values or bool(re.search(r"\bred\s+flag\b|\bredflag\b",msg))
    safety=any(code in status_values for code in (4,6,7)) or bool(re.search(r"safety car|virtual safety car|vsc",msg))
    weather=race.get("weather",pd.DataFrame());rain=[]
    if isinstance(weather,pd.DataFrame) and not weather.empty:
        col=next((c for c in ("Rainfall","rainfall","rain") if c in weather),None)
        if col:rain=pd.to_numeric(weather[col],errors="coerce").dropna().astype(float).tolist()
    wet=any(x>0 for x in rain) or bool(re.search(r"wet track|rain started|rainfall detected|track is wet",msg))
    mixed=bool(rain and any(x>0 for x in rain) and any(x<=0 for x in rain))
    critical=sum(code in (4,5,6,7) for code in status_values)
    green_share=(sum(code==1 for code in status_values)/len(status_values)) if status_values else None
    status_available=bool(status_values or messages)
    weather_available=bool(rain) or bool(re.search(r"rain|wet",msg))
    return {"red_flag":bool(red),"safety_car":bool(safety),"wet_conditions":bool(wet),"mixed_weather":bool(mixed),"status_available":status_available,"weather_available":weather_available,"green_lap_share":green_share,"status_samples":len(status_values),"critical_status_samples":critical}

def strategy_cross_validation(races:list[dict[str,Any]],*,pit_loss_s:float=22.0)->dict[str,Any]:
    """LOO validation after excluding red-flagged, mixed/wet, and non-green/unverified races."""
    results=[];eligible=[]
    for race in races:
        tags=classify_race_conditions(race);reason=[]
        has_status_sources=any(k in race for k in ("track_status","race_control"))
        has_weather_source="weather" in race
        if tags["red_flag"]:reason.append("red-flagged race")
        if tags["mixed_weather"]:reason.append("mixed-weather race")
        elif tags["wet_conditions"]:reason.append("wet race; dry validation only")
        if has_status_sources and not tags["status_available"]:reason.append("track/race-control status unavailable; cannot verify mostly green")
        elif tags["green_lap_share"] is not None and tags["green_lap_share"]<.90:reason.append(f"not mostly green (green status share {tags['green_lap_share']:.1%} < 90%)")
        if has_weather_source and not tags["weather_available"]:reason.append("weather observations unavailable; cannot verify dry conditions")
        if reason:
            results.append({"race":race.get("name","Unknown race"),"available":False,"reason":"; ".join(reason),"conditions":tags,"excluded_from_validation":True})
        else:
            race=dict(race);race["_condition_tags"]=tags;eligible.append(race)
    for i,holdout in enumerate(eligible):
        train=[r for j,r in enumerate(eligible) if j!=i]
        allfits=[]
        for r in train:
            fit,_=_fit_stints(r.get("laps",pd.DataFrame()),r.get("drivers",{}))
            allfits.extend(f for f in fit if not f.get("confounded_negative_slope"))
        bycompound=defaultdict(list)
        for f in allfits:bycompound[f["compound"]].append(f["slope_s_per_lap"])
        rates={c:float(np.median(v)) for c,v in bycompound.items() if len(v)>=MIN_STINTS_PER_GROUP}
        frame=holdout.get("laps",pd.DataFrame());lapnos=pd.to_numeric(frame.get("LapNumber",pd.Series(dtype=float)),errors="coerce").dropna()
        observed=_observed_strategy(frame);race_n=int(lapnos.max()) if len(lapnos) else 0
        model=_race_laps_and_ages(frame,rates,race_n,pit_loss_s) if len(rates)>=1 else {"available":False,"reason":"No compound had enough 12+ lap training stints in the other eligible dry races."}
        if not model.get("available") or not observed.get("available"):
            results.append({"race":holdout.get("name","Unknown race"),"available":False,"reason":model.get("reason","Observed race strategy missing."),"training_races":len(train),"conditions":holdout.get("_condition_tags")})
            continue
        pref=model["plans"][model["preferred"]]["stops"];w=observed.get("winner_stops");modal=observed.get("modal_field_stops")
        match=(pref==w) or (pref==modal);tags=holdout.get("_condition_tags",{})
        reasons=[] if match else ["Traffic and safety-car effects cannot be separated with this simplified model; no causal reason is assigned."]
        results.append({"race":holdout.get("name","Unknown race"),"available":True,"training_races":len(train),"predicted_stops":pref,"predicted_strategy":model["preferred"],"winner":observed.get("winner"),"winner_stops":w,"modal_field_stops":modal,"modal_field_count":observed.get("modal_field_count"),"field_sample_size":observed.get("field_sample_size"),"agreement":bool(match),"failure_reasons":reasons,"race_laps":race_n,"conditions":tags,"model":model})
    valid=[r for r in results if r.get("available")]
    n=len(valid);agree=sum(r["agreement"] for r in valid);rate=agree/n if n else None
    # Wilson 95% binomial interval; descriptive unless at least five held-out races.
    if n:
        z=1.96;den=1+z*z/n;center=(rate+z*z/(2*n))/den;half=z*sqrt(rate*(1-rate)/n+z*z/(4*n*n))/den;ci=[max(0,center-half),min(1,center+half)]
    else:ci=[None,None]
    enough=n>=MIN_RACES_FOR_CONCLUSIVE_AGREEMENT
    return {"available":n>0,"method":"leave-one-race-out after excluding red-flagged, wet/mixed-weather, status-unverified and <90% green-status races; compare predicted stop count with winner or modal field; Wilson 95% interval.","pit_loss_s_per_stop":pit_loss_s,"agreement_count":agree,"sample_races":n,"races_requested":len(races),"excluded_races":[r for r in results if r.get('excluded_from_validation')],"safety_car_races":[r for r in valid if r.get('conditions',{}).get('safety_car')],"dry_mostly_green_races":n,"agreement_rate":rate,"ci95_low":ci[0],"ci95_high":ci[1],"minimum_conclusive_races":MIN_RACES_FOR_CONCLUSIVE_AGREEMENT,"conclusive":enough,"takeaway":f"agreement {agree}/{n} = {rate:.0%}; {'meets' if enough else 'does not meet'} the minimum {MIN_RACES_FOR_CONCLUSIVE_AGREEMENT}-race validation sample" if n else "no clear conclusion (no eligible validation races)","races":results,"failure_cases":[r for r in valid if not r["agreement"]]}

def build_findings(qualifying_data:dict[str,Any],race_data:dict[str,Any],race_corpus:list[dict[str,Any]],driver1:str,driver2:str,*,pit_loss_s:float=22.0)->dict[str,Any]:
    qlaps=qualifying_data.get("laps",pd.DataFrame());gap=None
    try:gap=_seconds(lap_time_for(qlaps,driver1))-_seconds(lap_time_for(qlaps,driver2))
    except (KeyError,ValueError):pass
    q1=qualifying_attribution(qualifying_data.get("telemetry",{}).get(driver1,pd.DataFrame()),qualifying_data.get("telemetry",{}).get(driver2,pd.DataFrame()),gap if gap is not None else float("nan"),qualifying_data.get("corners"),driver1=driver1,driver2=driver2) if gap is not None else {"available":False,"reason":"Official best-lap times for both drivers are unavailable.","sample_laps":{"driver1":0,"driver2":0},"segments":[],"phases":[]}
    dmap={str(d.get("abbreviation")):d for d in race_data.get("drivers",[])}
    tyres=tyre_degradation(race_data.get("laps",pd.DataFrame()),dmap,driver1=driver1,driver2=driver2)
    strategy=strategy_cross_validation(race_corpus,pit_loss_s=pit_loss_s)
    total_laps=sum(int(x.get("laps",0)) for x in tyres.get("stints",[]))
    return {"metadata":{"event":qualifying_data.get("event",race_data.get("event","Unknown event")),"year":qualifying_data.get("year",race_data.get("year")),"qualifying_session":qualifying_data.get("session_name","Qualifying"),"race_session":race_data.get("session_name","Race"),"source":"OpenF1 historical API","drivers":[driver1,driver2],"data_laps":total_laps,"fuel_burn_benefit_s_per_lap":FUEL_BURN_BENEFIT_S_PER_LAP,"pit_loss_s_per_stop":pit_loss_s,"excluded_laps":tyres.get("excluded",{}),"known_limitations":["Each qualifying telemetry distance trace is independently rescaled to a shared normalized lap fraction; no GPS nearest-line map matching is performed, and segment-count sensitivity is only a binning check.","Fuel burn is approximated at 0.030 s/lap and is not measured; a 0.02/0.03/0.04/0.06 sensitivity is reported.","Negative tyre-age slopes are likely confounded by track evolution, fuel and pace management and excluded from degradation comparisons; the 12-lap minimum and lap-number control do not eliminate residual confounding.","Race-condition filtering joins recorded status/control events and weather to laps; missing status/weather makes the race ineligible. Strategy assumes equal compound baseline pace, fixed pit loss, linear wear and no traffic/undercut."],"minimums":{"laps_per_stint":MIN_STINT_LAPS,"stints_per_comparison_group":MIN_STINTS_PER_GROUP,"validation_races_for_conclusive_agreement":MIN_RACES_FOR_CONCLUSIVE_AGREEMENT}},"qualifying_gap":q1,"tyres":tyres,"strategy":strategy}

def lap_time_for(laps:pd.DataFrame,driver:str):
    if laps is None or laps.empty or "Driver" not in laps or "LapTime" not in laps:raise KeyError(driver)
    rows=laps.loc[laps.Driver.astype(str).eq(str(driver))].copy();seconds=_lap_seconds(rows.LapTime).dropna()
    if seconds.empty:raise ValueError(driver)
    return seconds.min()

def _clean_text(text:str)->list[str]:
    text=text.replace("`","").replace("**","").replace("#","").replace("|"," ")
    return [re.sub(r"\s+"," ",x).strip()[:150] for x in text.splitlines() if x.strip()]

def findings_markdown(result:dict[str,Any])->str:
    m=result["metadata"];q=result["qualifying_gap"];ty=result["tyres"];st=result["strategy"]
    lines=[f"# Findings · {m.get('event')} {m.get('year')}",f"Source: {m.get('source')} · qualifying {m.get('qualifying_session')} · race {m.get('race_session')}","", "## 1. Where does the qualifying lap gap come from?",f"Method: {q.get('method','unavailable')}. Brake if Brake > 0, or throttle <=10% with deceleration <=-1.5 km/h/s; acceleration if throttle >=70% and acceleration >=+1.5 km/h/s; otherwise cornering if channels exist."]
    if q.get("available"):
        lines.append(f"Result: official gap {q['official_gap_s']:+.3f}s; segment total {q['segment_gap_s']:+.3f}s; residual {q['residual_s']:+.3f}s. Largest absolute phase contribution: {q.get('largest_phase') or 'unknown'}. Sample: 1 qualifying lap per driver, {q['telemetry_samples']['driver1']} and {q['telemetry_samples']['driver2']} telemetry samples.")
        lines.append("Segment | Phase | Delta s | Cumulative s")
        for x in q["segments"]:lines.append(f"{x['segment']} | {x['phase']} | {x['delta_s']:+.3f} | {x['cumulative_s']:+.3f}")
    else:lines.append(f"Result unavailable: {q.get('reason')}")
    lines.extend(["Caveat: single-lap attribution is descriptive, not inferential; unobserved telemetry intervals remain in the reported residual.","Takeaway: no inferential claim is made from one lap per driver.","", "## 2. How fast do tyres degrade?",f"Method: clean laps; OLS by driver/stint; fuel correction +{ty.get('fuel_burn_benefit_s_per_lap',FUEL_BURN_BENEFIT_S_PER_LAP):.3f}s per tyre-age lap; t-based slope intervals; 2,000-resample stint bootstrap. Minimum {ty.get('minimum_laps_per_stint',MIN_STINT_LAPS)} laps per stint."])
    lines.append(f"Result: {len(ty.get('stints',[]))} eligible stints, {ty.get('sample_laps_used',0)} laps used; excluded {m.get('excluded_laps',{}).get('excluded',0)} of {m.get('excluded_laps',{}).get('total',0)} race laps.")
    for x in ty.get("stints",[]):
        if x.get("confounded_negative_slope"):lines.append(f"FLAGGED, not degradation: {x['driver']} · {x['team']} · {x['compound']} · n={x['laps']}: slope {x['slope_s_per_lap']:+.4f}s/lap; likely confounded by track evolution, fuel and pace management.")
        else:lines.append(f"{x['driver']} · {x['team']} · {x['compound']} · stint n={x['laps']}: {x['slope_s_per_lap']:+.4f}s/lap (SE {x['standard_error']:.4f}; 95% CI [{x['ci95_low']:+.4f}, {x['ci95_high']:+.4f}]; R² {x['r_squared']:.3f}).")
    for x in ty.get("fuel_sensitivity",[]):
        c=x.get("comparison",{});lines.append(f"Fuel sensitivity {x['fuel_burn_benefit_s_per_lap']:.2f}s/age-lap: {c.get('group_a','n/a')} − {c.get('group_b','n/a')}, difference {c.get('difference')}, 95% CI [{c.get('ci95_low')}, {c.get('ci95_high')}], n={c.get('n_a')}/{c.get('n_b')}; {c.get('takeaway',c.get('reason','not estimable'))}.")
    control=ty.get("track_evolution_control",{})
    lines.append(f"Track-evolution control: {control.get('tyre_age_slope_s_per_lap')} s/lap, 95% CI [{control.get('ci95_low')}, {control.get('ci95_high')}], lap n={control.get('lap_count')}; {control.get('reason',control.get('interpretation','unavailable'))}.")
    for name,cmp in (("Compound comparison",ty.get("compound_comparison",{})),("Team comparison",ty.get("team_comparison",{}))):
        if cmp.get("available"):lines.append(f"{name}: Δ {cmp['difference']:+.4f}s/lap; 95% bootstrap CI [{cmp['ci95_low']:+.4f}, {cmp['ci95_high']:+.4f}], independent stints n={cmp['n_a']} vs {cmp['n_b']}. Takeaway: {cmp['takeaway']}.")
        else:lines.append(f"{name}: unavailable; {cmp.get('reason','insufficient sample')}. Takeaway: no clear difference.")
    lines.extend(["Caveat: observational slopes are noisy and may be confounded; intervals that include zero mean no clear difference.","Takeaway: inspect intervals and sample counts; do not infer compound/team effects from under-sized groups.","", "## 3. Can the strategy model recommend sensible pit windows?",f"Method: leave-one-race-out, fitted on other races only; fixed pit loss {st.get('pit_loss_s_per_stop',22):.1f}s; equal compound baseline pace; lowest non-negative degradation rate; search one- vs two-stop windows."])
    if st.get("available"):
        lines.append(f"Result: agreement with winner or modal field stop count {st['agreement_count']}/{st['sample_races']} = {st['agreement_rate']:.1%}; Wilson 95% CI [{st['ci95_low']:.1%}, {st['ci95_high']:.1%}]. Minimum for a conclusive agreement rate: {st['minimum_conclusive_races']} races. {st['takeaway']}.")
        for r in st.get("races",[]):
            if r.get("available"):lines.append(f"{r['race']}: predicted {r['predicted_stops']} stops; winner {r.get('winner_stops')} stops; field mode {r.get('modal_field_stops')} stops ({r.get('modal_field_count')}/{r.get('field_sample_size')}); agreement {r['agreement']}; failure notes: {'; '.join(r.get('failure_reasons',[])) or 'none recorded'}.")
            else:lines.append(f"{r.get('race')}: excluded from agreement denominator — {r.get('reason')}")
    else:lines.append(f"Result unavailable: {st.get('takeaway','no eligible validation races')}; races requested n={st.get('races_requested',0)}.")
    lines.extend(["Caveat: this simplified relative-time model omits compound baseline pace, safety cars, traffic, weather and nonlinear wear. Failure causes are not assigned without evidence.","Takeaway: strategy-agreement rate is descriptive until the minimum validation sample is met.","", "## Data and assumptions",f"Data source: {m.get('source')}. Event: {m.get('event')} {m.get('year')}. Fuel-burn benefit assumption: {m.get('fuel_burn_benefit_s_per_lap'):.3f}s/lap. Pit-loss assumption: {m.get('pit_loss_s_per_stop'):.1f}s/stop.",f"Tyre laps: used {m.get('excluded_laps',{}).get('used',0)}, excluded {m.get('excluded_laps',{}).get('excluded',0)} / {m.get('excluded_laps',{}).get('total',0)}; qualifying samples 1 lap per selected driver; validation races requested {st.get('races_requested',0)}, eligible {st.get('sample_races',0)}.","Limitations: "+" ".join(m.get("known_limitations",[]))])
    return "\n".join(lines)+"\n"

def minimal_pdf(markdown:str)->bytes:
    """Generate a dependency-free, multi-page text PDF summary from the markdown."""
    lines=[]
    for line in _clean_text(markdown):
        while len(line)>92:
            cut=line.rfind(" ",0,92)
            if cut<20:cut=92
            lines.append(line[:cut]);line=line[cut:].strip()
        if line:lines.append(line)
    chunks=[lines[i:i+47] for i in range(0,len(lines),47)] or [["No findings available"]]
    objs=[]
    def add(obj:bytes)->int:objs.append(obj);return len(objs)
    font=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id=add(b"")
    page_ids=[]
    for chunk in chunks:
        stream=["BT","/F1 9 Tf","45 790 Td","12 TL"]
        for text in chunk:
            safe=text.encode("latin-1","replace").decode("latin-1").replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
            stream.append(f"({safe}) Tj T*")
        stream.append("ET");payload="\n".join(stream).encode("latin-1")
        content=add(b"<< /Length "+str(len(payload)).encode()+b" >>\nstream\n"+payload+b"\nendstream")
        page=add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 {font} 0 R >> >> /Contents {content} 0 R >>".encode())
        page_ids.append(page)
    objs[pages_id-1]=f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(page_ids)} >>".encode()
    catalog=add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");offsets=[0]
    for i,obj in enumerate(objs,1):offsets.append(len(out));out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(out);out.extend(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(objs)+1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(out)
