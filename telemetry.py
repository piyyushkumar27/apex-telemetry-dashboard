"""Lap comparison chart preparation."""
from __future__ import annotations
import pandas as pd


def comparison_delta(lap1: pd.DataFrame, lap2: pd.DataFrame, points: int = 400) -> pd.DataFrame:
    """Interpolate cumulative times over common distance; positive means Driver 1 is slower/behind."""
    required = {"Distance", "SessionTime"}
    if lap1.empty or lap2.empty or not required.issubset(lap1) or not required.issubset(lap2):
        return pd.DataFrame(columns=["Distance", "Delta"])
    def trace(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
        f = frame.dropna(subset=["Distance", "SessionTime"]).sort_values("Distance")
        t = (f["SessionTime"] - f["SessionTime"].iloc[0]).dt.total_seconds()
        return f["Distance"], t
    x1, t1 = trace(lap1); x2, t2 = trace(lap2)
    end = min(float(x1.max()), float(x2.max()))
    if end <= 0: return pd.DataFrame(columns=["Distance", "Delta"])
    x = pd.Series(__import__('numpy').linspace(0, end, points))
    a = __import__('numpy').interp(x, x1, t1); b = __import__('numpy').interp(x, x2, t2)
    return pd.DataFrame({"Distance": x, "Delta": a-b})
