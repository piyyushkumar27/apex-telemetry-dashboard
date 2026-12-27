import pytest

# src.race_engineer renders Plotly HTML for the archived Streamlit app; plotly is
# deliberately not in requirements.txt, so skip these tests where it is absent.
pytest.importorskip("plotly", reason="optional Plotly rendering is not installed")

import numpy as np
import pandas as pd
from src.race_engineer import prepare_engineer_payload


def sample_frame(offset=0):
    x=np.arange(1200,dtype=float)
    return pd.DataFrame({"Distance":x,"Speed":x%300+offset,"Throttle":x%101,"Brake":(x%7==0).astype(float),"X":np.cos(x/100)*100,"Y":np.sin(x/100)*100,"nGear":x%8})


def test_payload_caps_points_at_600_and_aligns_drivers():
    result=prepare_engineer_payload(sample_frame(),sample_frame(1),"NOR","GAS","#ff0000","#00ffff",limit=1000)
    n=len(result["distance"])
    assert n<=600
    assert len(result["drivers"])==2
    for driver in result["drivers"]:
        for field in ("Speed","Throttle","Brake","X","Y","nGear"):
            assert len(driver[field])==n
    assert len(result["distance"]) == len(result["drivers"][0]["Speed"]) == len(result["drivers"][1]["Speed"])
    assert np.all(np.diff(result["distance"]) > 0)


def test_payload_is_finite_json_safe_and_both_traces_share_axis():
    a=sample_frame();b=sample_frame(3)
    a.loc[10,"Speed"]=np.nan;b.loc[30,"X"]=np.nan
    result=prepare_engineer_payload(a,b,"NOR","GAS","#123456","#abcdef",limit=80)
    assert len(result["distance"])==80
    assert all(np.isfinite(v) for driver in result["drivers"] for key in ("Speed","Throttle","Brake","X","Y","nGear","elapsed") for v in driver[key])
    assert len(result["drivers"][0]["elapsed"]) == len(result["distance"])
