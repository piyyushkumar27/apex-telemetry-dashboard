"""Offline tests for OpenF1 transformations and bounded HTTP retry behavior."""
from __future__ import annotations
import pandas as pd
import pytest
import requests
from src import data_openf1 as api


def test_lap_telemetry_slicing_and_brake_conversion():
    start="2024-05-25T14:00:00+00:00"
    lap={"DateStart":pd.Timestamp(start),"LapDuration":2.0}
    rows=[
        {"date":"2024-05-25T13:59:59+00:00","speed":36,"throttle":10,"brake":100},
        {"date":"2024-05-25T14:00:00+00:00","speed":36,"throttle":20,"brake":100,"n_gear":2},
        {"date":"2024-05-25T14:00:01+00:00","speed":36,"throttle":80,"brake":0,"n_gear":3},
        {"date":"2024-05-25T14:00:02+00:00","speed":36,"throttle":90,"brake":0,"n_gear":4},
        {"date":"2024-05-25T14:00:03+00:00","speed":36,"throttle":90,"brake":0},
    ]
    out=api.slice_lap_telemetry(lap,rows)
    assert len(out)==3
    assert out.Brake.tolist()==[1,0,0]
    assert out.Throttle.tolist()==[20,80,90]
    assert out.Distance.iloc[-1]==pytest.approx(20)
    assert out.Time.iloc[0]==pd.Timedelta(0)


def test_track_status_and_race_control_are_attached_to_lap_intervals():
    start=pd.Timestamp('2024-01-01T00:00:00Z')
    laps=pd.DataFrame({"DateStart":[start+pd.Timedelta(seconds=30*i) for i in range(4)],"LapDuration":[30]*4})
    control=[{"date":(start-pd.Timedelta(seconds=1)).isoformat(),"flag":"GREEN","category":"Flag"},{"date":(start+pd.Timedelta(seconds=40)).isoformat(),"message":"SAFETY CAR DEPLOYED","category":"SafetyCar"},{"date":(start+pd.Timedelta(seconds=100)).isoformat(),"message":"RED FLAG","category":"Flag"}]
    out=api.apply_track_status_to_laps(laps,[],control)
    assert out.TrackStatus.iloc[0]=='1'
    assert '4' in out.TrackStatus.iloc[1] and '4' in out.TrackStatus.iloc[2]
    assert '5' in out.TrackStatus.iloc[3]


def test_same_compound_separate_stints_remain_separate():
    from src.tyres import extract_stints
    frame=pd.DataFrame({"Driver":["VER"]*4,"LapNumber":[1,2,3,4],"Compound":["SOFT"]*4,"Stint":[1,1,2,2]})
    stints=extract_stints(frame,["VER"])
    assert stints.Stint.tolist()==[1,2]
    assert stints.Laps.tolist()==[2,2]


def test_distance_integration_converts_kmh_to_metres():
    frame=pd.DataFrame({"date":["2024-01-01T00:00:00Z","2024-01-01T00:00:01Z","2024-01-01T00:00:02Z"],"speed":[36,36,36]})
    out=api.integrate_distance(frame)
    assert out.Distance.tolist()==pytest.approx([0,10,20])


def test_stint_and_pit_mapping():
    laps=[]
    for n in range(1,5):
        laps.append({"driver_number":1,"lap_number":n,"lap_duration":90+n,"duration_sector_1":30,"duration_sector_2":30,"duration_sector_3":30,"date_start":f"2024-01-01T00:0{n}:00Z","is_pit_out_lap":False})
    stints=[{"driver_number":1,"stint_number":1,"lap_start":1,"lap_end":2,"compound":"SOFT","tyre_age_at_start":0},{"driver_number":1,"stint_number":2,"lap_start":3,"lap_end":4,"compound":"MEDIUM","tyre_age_at_start":2}]
    pits=[{"driver_number":1,"lap_number":1,"lane_duration":2372.6},{"driver_number":1,"lap_number":2,"lane_duration":22.1}]
    out=api.build_laps_frame(laps,[{"driver_number":1,"name_acronym":"VER"}],stints,pits)
    assert out.Driver.tolist()==["VER"]*4
    assert out.Compound.tolist()==["SOFT","SOFT","MEDIUM","MEDIUM"]
    assert out.Stint.tolist()==[1,1,2,2]
    assert out.TyreLife.tolist()==[0,1,2,3]
    assert pd.notna(out.loc[out.LapNumber.eq(1),"PitInTime"].iloc[0])
    assert pd.isna(out.loc[out.LapNumber.eq(2),"PitInTime"].iloc[0])
    assert out.LapTime.iloc[0]==pd.Timedelta(seconds=91)


def test_request_retries_429_then_caches_json(monkeypatch,tmp_path):
    class Response:
        def __init__(self,status,payload=None):
            self.status_code=status;self._payload=payload;self.headers={"Retry-After":"0"}
        def json(self):return self._payload
        def raise_for_status(self):
            if self.status_code>=400: raise requests.HTTPError(f"HTTP {self.status_code}")
    calls=[]
    def fake_get(url,params,timeout):
        calls.append((url,params,timeout))
        return Response(429) if len(calls)==1 else Response(200,[{"meeting_key":1236}])
    monkeypatch.setattr(api.requests,"get",fake_get)
    monkeypatch.setattr(api,"_pace",lambda:None)
    monkeypatch.setattr(api.time,"sleep",lambda _:None)
    monkeypatch.setattr(api,"CACHE_DIR",tmp_path)
    first=api.get_json("meetings",{"year":2024})
    second=api.get_json("meetings",{"year":2024})
    assert first==second==[{"meeting_key":1236}]
    assert len(calls)==2


def test_request_retries_5xx(monkeypatch,tmp_path):
    class Response:
        def __init__(self,status,payload=None):self.status_code=status;self._payload=payload;self.headers={}
        def json(self):return self._payload
        def raise_for_status(self):
            if self.status_code>=400:raise requests.HTTPError(str(self.status_code))
    responses=iter([Response(503),Response(200,[{"session_key":9519}])]);calls=[]
    monkeypatch.setattr(api.requests,"get",lambda *a,**k:(calls.append(1) or next(responses)))
    monkeypatch.setattr(api,"_pace",lambda:None);monkeypatch.setattr(api.time,"sleep",lambda _:None);monkeypatch.setattr(api,"CACHE_DIR",tmp_path)
    assert api.get_json("sessions",{"meeting_key":1236})==[{"session_key":9519}]
    assert len(calls)==2


def test_continued_429_has_distinct_rate_limit_error(monkeypatch,tmp_path):
    class Response:
        status_code=429;headers={}
    monkeypatch.setattr(api.requests,"get",lambda *a,**k:Response())
    monkeypatch.setattr(api,"_pace",lambda:None)
    monkeypatch.setattr(api.time,"sleep",lambda _:None)
    monkeypatch.setattr(api,"CACHE_DIR",tmp_path)
    with pytest.raises(api.RateLimitedError):api.get_json("laps",{"session_key":1})


def test_coverage_starts_2023():
    assert api.season_range()[0]==2023
