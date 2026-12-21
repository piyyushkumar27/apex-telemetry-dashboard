"""Select the active F1 data provider in one place."""
from __future__ import annotations
import os

# Set DATA_SOURCE to "fastf1" to use the optional authenticated FastF1 backend.
DATA_SOURCE = os.getenv("DATA_SOURCE", "openf1").strip().lower()
if DATA_SOURCE not in {"openf1", "fastf1"}:
    DATA_SOURCE = "openf1"
