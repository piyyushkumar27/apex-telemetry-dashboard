"""Tyre stint extraction, clean-lap filtering and degradation regression."""
from __future__ import annotations
import numpy as np
import pandas as pd

FUEL_CORRECTION_S_PER_LAP = 0.03  # Approximate fuel-mass correction; not a physical car model.
COMPOUND_COLORS = {"SOFT":"#ed2939", "MEDIUM":"#ffd12e", "HARD":"#f2f2f2", "INTERMEDIATE":"#38b44a", "WET":"#1687ff"}

def clean_laps(laps: pd.DataFrame, driver: str | list[str] | None = None) -> pd.DataFrame:
    """Filter invalid, in/out, safety-car and unusually slow laps where fields exist."""
    if laps is None or laps.empty: return pd.DataFrame() if laps is None else laps.copy()
    out = laps.copy()
    if driver is not None and "Driver" in out:
        out = out.loc[out.Driver.isin(driver) if isinstance(driver,(list,tuple,set)) else out.Driver.eq(driver)].copy()
    for col in ("Deleted", "IsAccurate"):
        if col in out:
            out = out.loc[out[col].fillna(False).astype(bool) if col == "IsAccurate" else ~out[col].fillna(False).astype(bool)]
    if "PitInTime" in out: out = out.loc[out.PitInTime.isna()]
    if "PitOutTime" in out: out = out.loc[out.PitOutTime.isna()]
    if "TrackStatus" in out:
        out = out.loc[~out.TrackStatus.astype(str).str.contains("4|5|6|7", regex=True, na=False)]
    if "LapTime" in out:
        sec = out.LapTime.map(lambda x: x.total_seconds() if hasattr(x, "total_seconds") else pd.to_numeric(x, errors="coerce"))
        valid = sec.dropna()
        if not valid.empty: out = out.loc[sec <= valid.groupby(out.loc[valid.index, "Driver"]).transform("min").reindex(sec.index) * 1.07] if "Driver" in out else out.loc[sec <= valid.min()*1.07]
    return out

def extract_stints(laps: pd.DataFrame, drivers: list[str] | None = None) -> pd.DataFrame:
    """Return contiguous tyre stints grouped by driver, compound and stint number."""
    cols = ["Driver","Stint","Compound","Start Lap","End Lap","Laps"]
    if laps is None or laps.empty or not {"Driver","LapNumber","Compound"}.issubset(laps): return pd.DataFrame(columns=cols)
    f = laps.copy(); f = f[f.Driver.isin(drivers)] if drivers else f
    f = f.sort_values(["Driver","LapNumber"])
    if "Stint" in f and f["Stint"].notna().any():
        # OpenF1 numbers same-compound qualifying runs as separate stints.
        f["_group"] = f["Stint"].where(f["Stint"].notna(), f.groupby("Driver")["Compound"].transform(lambda s:s.ne(s.shift()).cumsum()))
    else:
        f["_group"] = f.groupby("Driver")["Compound"].transform(lambda s: s.ne(s.shift()).cumsum())
    rows=[]
    for (drv, stint), g in f.groupby(["Driver","_group"], sort=False):
        g=g.dropna(subset=["LapNumber"])
        if g.empty: continue
        rows.append({"Driver":drv,"Stint":int(stint),"Compound":str(g.Compound.iloc[0]).upper(),"Start Lap":int(g.LapNumber.min()),"End Lap":int(g.LapNumber.max()),"Laps":int(g.LapNumber.nunique())})
    return pd.DataFrame(rows,columns=cols)

def fit_degradation(laps: pd.DataFrame, drivers: list[str] | None = None) -> pd.DataFrame:
    """Fit clean lap-time versus tyre age per stint, using an approximate fuel correction."""
    cols=["Driver","Stint","Compound","Laps used","Slope (s/lap)","Intercept","R squared"]
    if laps is None or laps.empty or not {"Driver","LapTime","TyreLife","Compound"}.issubset(laps): return pd.DataFrame(columns=cols)
    f=clean_laps(laps, None)
    if drivers and "Driver" in f: f=f[f.Driver.isin(drivers)]
    if "Stint" not in f: f=f.copy(); f["Stint"]=f.groupby("Driver")["Compound"].transform(lambda s:s.ne(s.shift()).cumsum())
    def sec(x): return x.total_seconds() if hasattr(x,"total_seconds") else pd.to_numeric(x,errors="coerce")
    f["_time"]=f.LapTime.map(sec); f["_age"]=pd.to_numeric(f.TyreLife,errors="coerce")
    rows=[]
    for (drv,stint),g in f.groupby(["Driver","Stint"]):
        g=g.dropna(subset=["_time","_age"])
        if len(g)<6: continue
        # Correct for approximate fuel burn since a stint's first usable lap.
        x=g._age.to_numpy(float); y=g._time.to_numpy(float) - (x-x.min())*FUEL_CORRECTION_S_PER_LAP
        slope,intercept=np.polyfit(x,y,1); pred=slope*x+intercept
        ss_res=float(np.sum((y-pred)**2)); ss_tot=float(np.sum((y-y.mean())**2)); r2=1-ss_res/ss_tot if ss_tot else 1.0
        rows.append({"Driver":drv,"Stint":stint,"Compound":str(g.Compound.iloc[0]).upper(),"Laps used":len(g),"Slope (s/lap)":float(slope),"Intercept":float(intercept),"R squared":float(r2)})
    return pd.DataFrame(rows,columns=cols)
