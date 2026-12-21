"""Team colour helpers with resilient FastF1 3.x support."""
from __future__ import annotations
from typing import Any

FALLBACK = {"VER":"#3671C6", "PER":"#3671C6", "LEC":"#E8002D", "SAI":"#E8002D", "HAM":"#00D7B6", "RUS":"#00D7B6", "NOR":"#FF8700", "PIA":"#FF8700", "ALO":"#229971", "STR":"#229971", "GAS":"#0093CC", "OCO":"#0093CC", "TSU":"#6692FF", "LAW":"#6692FF", "ALB":"#64C4FF", "COL":"#64C4FF", "HUL":"#52E252", "BOR":"#52E252", "MAG":"#B6BABD", "BOT":"#C92D4B", "ZHO":"#C92D4B"}

def driver_color(session: Any, abbreviation: str) -> str:
    """Get FastF1's driver plotting colour, falling back to known team colours."""
    try:
        import fastf1.plotting
        color = fastf1.plotting.get_driver_color(abbreviation, session)
        if color: return str(color)
    except Exception:
        pass
    return FALLBACK.get(abbreviation.upper(), "#dddddd")
