"""Pure-logic tests use synthetic tables only; no network calls."""
import pytest

# src.data is the legacy FastF1 loader. FastF1 is deliberately not in requirements.txt
# (the API reads OpenF1 through src.data_openf1), so skip these tests where it is absent.
pytest.importorskip("fastf1", reason="optional legacy FastF1 loader is not installed")

import numpy as np
import pandas as pd
from src.tyres import extract_stints,fit_degradation,clean_laps
from src.replay import build_replay_frames,mini_sector_wins
from src.insights import delta_insight,degradation_insight,braking_insight
from src.colors import driver_color
from src.data import _records,extract_corners,load_session_data
from src.telemetry import comparison_delta

def test_extract_stints_groups_compound_changes():
    f=pd.DataFrame({'Driver':['A']*5,'LapNumber':[1,2,3,4,5],'Compound':['SOFT','SOFT','MEDIUM','MEDIUM','HARD']})
    out=extract_stints(f,['A']);assert out['Compound'].tolist()==['SOFT','MEDIUM','HARD'];assert out.Laps.tolist()==[2,2,1]

def test_degradation_regression_clean_laps_and_fuel_adjustment():
    age=np.arange(1,9); times=90+0.08*age
    f=pd.DataFrame({'Driver':['A']*8,'Stint':[1]*8,'Compound':['MEDIUM']*8,'TyreLife':age,'LapTime':pd.to_timedelta(times,unit='s'),'IsAccurate':[True]*8})
    result=fit_degradation(f,['A']);assert len(result)==1
    assert abs(result.iloc[0]['Slope (s/lap)']-0.05)<1e-6
    assert result.iloc[0]['Laps used']==8

def test_clean_laps_removes_slow_and_pit_laps():
    f=pd.DataFrame({'Driver':['A']*3,'LapTime':pd.to_timedelta([90,91,100],unit='s'),'PitInTime':[pd.NaT,pd.NaT,pd.Timedelta(seconds=1)]})
    assert len(clean_laps(f))==2

def test_replay_interpolates_caps_and_gap():
    a=pd.DataFrame({'Time':pd.to_timedelta([0,1,2],unit='s'),'X':[0,1,2],'Y':[0,0,0],'Distance':[0,100,200],'Speed':[10,20,30]})
    b=a.copy();b['Distance']=[0,80,160]
    out=build_replay_frames(a,b,.1,10)
    assert len(out)<=10 and out.Gap.iloc[-1]<0 and np.isclose(out.Time.iloc[-1],2)

def test_delta_and_replay_gap_share_positive_means_driver1_behind():
    distance=[0,10,20]
    t1=pd.to_timedelta([0,1.2,2.4],unit='s')
    t2=pd.to_timedelta([0,1.0,2.0],unit='s')
    lap1=pd.DataFrame({'Distance':distance,'SessionTime':t1})
    lap2=pd.DataFrame({'Distance':distance,'SessionTime':t2})
    delta=comparison_delta(lap1,lap2,points=3)
    pos1=pd.DataFrame({'Time':t1,'X':[0,8,16],'Y':[0,0,0],'Distance':distance,'Speed':[1,1,1]})
    pos2=pd.DataFrame({'Time':t2,'X':[0,10,20],'Y':[0,0,0],'Distance':distance,'Speed':[1,1,1]})
    replay=build_replay_frames(pos1,pos2,step_s=.1,max_frames=50)
    # At a shared intermediate time, Driver 1 has lost more elapsed time per distance
    # and is also spatially behind: both signed gaps must be positive.
    i=(replay.Time-1.5).abs().idxmin()
    assert delta.Delta.iloc[-1] > 0
    assert replay.Gap.iloc[i] > 0
    assert np.sign(delta.Delta.iloc[-1]) == np.sign(replay.Gap.iloc[i])

def test_mini_sectors_computes_winner():
    t=pd.to_timedelta([0,1,2,3],unit='s')
    a=pd.DataFrame({'Distance':[0,10,20,30],'SessionTime':t});b=pd.DataFrame({'Distance':[0,10,20,30],'SessionTime':t+pd.to_timedelta([0,.2,.4,.6],unit='s')})
    win,n=mini_sector_wins(a,b,3);assert n==3 and (win.Winner==1).all()

def test_insights_match_data_values():
    text=delta_insight(pd.DataFrame({'Delta':[0.0,1.25]}),'VER','LEC')
    assert 'VER' in text and '1.250 s' in text and 'behind' in text
    fits=pd.DataFrame([{'Driver':'LEC','Compound':'SOFT','Slope (s/lap)':.08}])
    assert 'LEC' in degradation_insight(fits) and '0.080' in degradation_insight(fits)
    brake=braking_insight(pd.DataFrame({'Distance':[10,20,30],'Brake':[0,1,1]}),'VER')
    assert '30 m' in brake

def test_session_load_with_unavailable_timing_has_clear_error(monkeypatch):
    import fastf1
    class SessionWithoutTiming:
        def load(self, **kwargs): return None
        @property
        def laps(self): raise RuntimeError("DataNotLoadedError")
    monkeypatch.setattr(fastf1,"get_session",lambda *args:SessionWithoutTiming())
    try:
        load_session_data(2024,"Monaco","Race")
        assert False, "Expected a helpful load error"
    except RuntimeError as exc:
        assert "no lap timing data" in str(exc)

def test_color_fallback_and_corner_plain_dataframe():
    assert driver_color(None,'VER')=='#3671C6'
    frame=extract_corners(pd.DataFrame({'Number':[1],'Letter':['A'],'Distance':[40],'extra':[5]}))
    assert list(frame.columns)==['Number','Letter','Distance'] and frame.iloc[0].Distance==40
    assert extract_corners(None).empty
