import numpy as np
import pandas as pd
from src.motion import motion_observer_html, track_canvas_html


def test_track_canvas_embeds_finite_real_trace_and_respects_reduced_motion():
    trace=pd.DataFrame({"Distance":[0,10,20],"X":[0,1,0],"Y":[0,1,2],"Speed":[50,120,80]})
    html=track_canvas_html(trace,"#e10600",reduced=True,highlight_distance=10)
    assert '"Distance":[0,10,20]' in html
    assert '"Speed":[50,120,80]' in html
    assert "reduce=true" in html
    assert "requestAnimationFrame(step)" in html


def test_track_canvas_sanitizes_nonfinite_samples_and_motion_installer_is_offline():
    trace=pd.DataFrame({"Distance":[0,1,2],"X":[0,np.nan,2],"Y":[0,1,2],"Speed":[50,np.inf,100]})
    html=track_canvas_html(trace,"#00d2be")
    assert "NaN" not in html and "Infinity" not in html
    motion=motion_observer_html(False)
    assert "MutationObserver" in motion
    assert "Plotly.js" not in motion
    assert "https://" not in motion
