"""Build cacheable synchronized position frames for a two-driver replay."""
from __future__ import annotations
import numpy as np
import pandas as pd

def build_replay_frames(pos1: pd.DataFrame, pos2: pd.DataFrame, step_s: float=0.1, max_frames: int=600) -> pd.DataFrame:
    """Interpolate both laps to a shared time grid; positive Gap means Driver 1 is behind."""
    required={"Time","X","Y"}
    if pos1 is None or pos2 is None or not required.issubset(pos1) or not required.issubset(pos2): return pd.DataFrame()
    def prepare(f):
        p=f.copy(); p["_t"]=pd.to_timedelta(p.Time).dt.total_seconds() if not pd.api.types.is_numeric_dtype(p.Time) else p.Time.astype(float)
        p=p.dropna(subset=["_t","X","Y"]).sort_values("_t").drop_duplicates("_t")
        for c in ["X","Y","Speed","Distance"]:
            if c not in p: p[c]=np.nan
        return p
    a,b=prepare(pos1),prepare(pos2)
    if len(a)<2 or len(b)<2: return pd.DataFrame()
    end=max(float(a._t.max()),float(b._t.max())); step=max(float(step_s),end/max(1,max_frames-1))
    grid=np.arange(0,end+step*.5,step)
    if len(grid)>max_frames: grid=np.linspace(0,end,max_frames)
    result=pd.DataFrame({"Time":grid})
    for label,p in [("1",a),("2",b)]:
        t=p._t.to_numpy()
        for c in ["X","Y","Speed","Distance"]:
            vals=p[c].to_numpy(dtype=float)
            valid=np.isfinite(vals)
            if valid.sum()<2: result[f"{c}{label}"]=np.nan; continue
            result[f"{c}{label}"]=np.interp(grid,t[valid],vals[valid],left=vals[valid][0],right=vals[valid][-1])
    result["Gap"]=result.Distance2-result.Distance1
    result.loc[result.Distance1.isna()|result.Distance2.isna(),"Gap"]=np.nan
    return result

def mini_sector_wins(lap1: pd.DataFrame, lap2: pd.DataFrame, sectors: int=25) -> tuple[pd.DataFrame,int]:
    """Compare elapsed times at equal-distance boundaries; return sector winners and driver-1 wins."""
    required={"Distance","SessionTime"}
    if not required.issubset(lap1) or not required.issubset(lap2): return pd.DataFrame(),0
    boundaries=np.linspace(0,min(lap1.Distance.max(),lap2.Distance.max()),sectors+1)
    rows=[]
    def interp(f,x):
        q=f.dropna(subset=["Distance","SessionTime"]).sort_values("Distance")
        sec=(q.SessionTime-q.SessionTime.iloc[0]).dt.total_seconds().to_numpy()
        return np.interp(x,q.Distance.to_numpy(),sec)
    t1,t2=interp(lap1,boundaries),interp(lap2,boundaries)
    for i in range(sectors):
        d1=t1[i+1]-t1[i];d2=t2[i+1]-t2[i]
        rows.append({"Sector":i+1,"Start":boundaries[i],"End":boundaries[i+1],"Winner":1 if d1<d2 else 2 if d2<d1 else 0})
    out=pd.DataFrame(rows);return out,int((out.Winner==1).sum())
