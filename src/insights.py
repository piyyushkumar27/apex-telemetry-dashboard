"""Small data-derived plain-English insight builders."""
from __future__ import annotations
import pandas as pd

def delta_insight(delta: pd.DataFrame, driver1: str, driver2: str) -> str:
    """Name the driver behind at the lap end; positive delta means Driver 1 is behind."""
    if delta is None or delta.empty or "Delta" not in delta: return "No valid delta data is available."
    v=float(delta.Delta.iloc[-1])
    if v > 0: return f"{driver1} is behind {driver2} by {v:.3f} s at the lap end."
    if v < 0: return f"{driver2} is behind {driver1} by {abs(v):.3f} s at the lap end."
    return f"{driver1} and {driver2} are level at the lap end."

def degradation_insight(fits: pd.DataFrame) -> str:
    """Report the largest available fitted degradation slope."""
    if fits is None or fits.empty: return "Not enough clean laps to estimate tyre degradation."
    row=fits.loc[fits["Slope (s/lap)"].abs().idxmax()]
    return f"{row.Driver}'s {row.Compound} stint has the largest fitted slope: {row['Slope (s/lap)']:.3f} s per lap."

def braking_insight(lap: pd.DataFrame, driver: str) -> str:
    """Report the farthest-distance threshold braking point in a telemetry trace."""
    if lap is None or lap.empty or not {"Distance","Brake"}.issubset(lap): return "Brake telemetry is unavailable."
    f=lap.loc[lap.Brake.astype(float)>0]
    if f.empty: return f"No braking event is present in {driver}'s displayed lap."
    return f"{driver}'s latest braking point in this lap is at {f.Distance.max():.0f} m."
