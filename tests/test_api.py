import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from api import main as api

client=TestClient(api.app)


def fixture_data():
    t=pd.date_range("2024-01-01",periods=20,freq="s",tz="UTC")
    laps=pd.DataFrame({"Driver":["NOR","GAS"],"LapTime":[pd.Timedelta(seconds=75.0),pd.Timedelta(seconds=75.312)],"LapNumber":[1,1],"Position":[1,2],"Compound":["SOFT","MEDIUM"],"TyreLife":[1,1],"Stint":[1,1]})
    return {"laps":laps,"drivers":[{"abbreviation":"NOR","number":"4","team":"McLaren"},{"abbreviation":"GAS","number":"10","team":"Alpine"}],"colors":{"NOR":"#ff8000","GAS":"#00aaff"},"corners":pd.DataFrame(),"pit_stops":pd.DataFrame(),"session_key":7,"driver_numbers":{"NOR":4,"GAS":10},"session_info":{"session_name":"Qualifying"},"event":"Test GP"}


def fixture_trace(offset=0):
    n=80;return pd.DataFrame({"Distance":np.linspace(0,5000,n),"SessionTime":pd.to_timedelta(np.linspace(0,75+offset,n),unit="s"),"Speed":np.linspace(100,300,n),"Throttle":np.linspace(0,100,n),"Brake":np.zeros(n),"nGear":np.full(n,7),"X":np.cos(np.linspace(0,6.2,n))*1000,"Y":np.sin(np.linspace(0,6.2,n))*800})


def patch_data(monkeypatch):
    d=fixture_data();monkeypatch.setattr(api,"session_data",lambda *a:d)
    monkeypatch.setattr(api,"telemetry",lambda session,driver:fixture_trace(0 if driver=="NOR" else .312))
    return d


def test_health_schedule_and_sessions(monkeypatch):
    monkeypatch.setattr(api,"schedule_frame",lambda year:pd.DataFrame([{"meeting_key":1,"meeting_name":"Test GP"}]))
    monkeypatch.setattr(api,"meeting_key",lambda year,event:1)
    monkeypatch.setattr(api,"cached",lambda key,loader,ttl=86400:pd.DataFrame([{"session_key":7,"session_name":"Qualifying"}]))
    assert client.get("/health").json()["official_affiliation"] is False
    assert len(client.get("/schedule?year=2024").json()["events"])==1
    assert client.get("/sessions?year=2024&event=Test%20GP").json()["sessions"][0]["session_name"]=="Qualifying"


def test_drivers_tyres_and_lap_comparison_cap(monkeypatch):
    d=patch_data(monkeypatch)
    monkeypatch.setattr(api,"session_data",lambda *a:d)
    response=client.get("/lap-comparison",params={"year":2024,"event":"Test GP","session":"Qualifying","driver1":"NOR","driver2":"GAS","points":600})
    assert response.status_code==200
    payload=response.json();assert len(payload["drivers"][0]["distance"])<=600
    assert payload["drivers"][0]["is_leader"] is True
    assert payload["drivers"][1]["gap_to_fastest"]==0.312
    assert payload["delta"]["label"]=="+ = Driver 1 behind"
    driver_payload=client.get("/drivers?year=2024&event=Test%20GP&session=Qualifying").json()
    assert driver_payload["colors"]["NOR"]=="#ff8000"
    enriched={d["abbreviation"]:d for d in driver_payload["drivers"]}
    assert enriched["NOR"]["position"]==1
    assert enriched["NOR"]["best_lap_seconds"]==75.0
    assert enriched["NOR"]["team_color_available"] is True
    groups=driver_payload["team_groups"]
    assert [g["team"] for g in groups]==["Alpine","McLaren"]
    assert groups[1]["drivers"][0]["abbreviation"]=="NOR"
    tyres=client.get("/tyres?year=2024&event=Test%20GP&session=Qualifying&driver1=NOR&driver2=GAS").json()
    assert {row["compound"] for row in tyres["stints"]}=={"SOFT","MEDIUM"}


def test_driver_colour_fallback_is_explicit():
    payload=api.enrich_driver_records({"drivers":[{"abbreviation":"UNK","number":"99","team":"Unknown"}],"colors":{},"laps":pd.DataFrame()})
    assert payload[0]["team_color"]=="#9a9a9a"
    assert payload[0]["team_color_available"] is False


def test_team_aggregates_use_session_data(monkeypatch):
    d=patch_data(monkeypatch);monkeypatch.setattr(api,"session_data",lambda *args:d)
    result=client.get("/analysis/teams?year=2024&event=Test%20GP&session=Qualifying").json()
    by_team={x["team"]:x for x in result["teams"]}
    assert by_team["McLaren"]["best_qualifying_seconds"]==75.0
    assert by_team["Alpine"]["best_qualifying_seconds"]==75.312
    assert by_team["McLaren"]["average_race_pace_seconds"]==75.0


def test_analysis_registry_every_frontend_section_and_unknown_error(monkeypatch):
    d=patch_data(monkeypatch)
    monkeypatch.setattr(api,"session_data",lambda *a:d)
    monkeypatch.setattr(api,"_findings_result",lambda *a,**k:{"available":True,"synthetic":True})
    monkeypatch.setattr(api.openf1,"load_weather",lambda *a:pd.DataFrame([{"AirTemp":25.0}]))
    base={"year":2024,"event":"Test GP","session":"Qualifying","driver1":"NOR","driver2":"GAS","drivers_csv":"NOR,GAS"}
    registry=client.get("/analysis/sections")
    assert registry.status_code==200
    sections=registry.json()["sections"]
    assert [s["id"] for s in sections]==[s["id"] for s in api.ANALYSIS_SECTIONS]
    failures=[]
    for section in sections:
        sid=section["id"]
        path=f"/analysis/{sid}"
        response=client.get(path,params=base)
        if response.status_code!=200:
            failures.append((sid,response.status_code,response.text))
        else:
            assert isinstance(response.json(),dict)
    assert failures==[]
    unknown=client.get("/analysis/not-a-real-section",params=base)
    assert unknown.status_code==404
    detail=unknown.json()["detail"]
    assert "Valid section names:" in detail
    assert all(section["id"] in detail for section in sections)


def test_track_replay_insights_and_analysis(monkeypatch):
    d=patch_data(monkeypatch);monkeypatch.setattr(api,"session_data",lambda *a:d)
    base={"year":2024,"event":"Test GP","session":"Qualifying","driver1":"NOR","driver2":"GAS"}
    assert len(client.get("/track",params=base).json()["traces"])==2
    replay=client.get("/replay",params=base).json();assert replay["sample_count"]<=600
    insight=client.get("/insights",params=base).json();assert insight["insights"]
    assert client.get("/analysis/race-pace",params=base).status_code==200
    assert client.get("/analysis/not-real",params=base).status_code==404


def test_laps_history_endpoint_degrades_missing_sectors_and_weather_to_null(monkeypatch):
    patch_data(monkeypatch)
    response=client.get("/laps",params={"year":2024,"event":"Test GP","session":"Qualifying"})
    assert response.status_code==200
    body=response.json()
    assert body["laps"] and body["corner_markers_available"] is False
    row=body["laps"][0]
    assert {"driver","driver_number","lap_number","position","lap_seconds","sector1_seconds","compound","tyre_life","stint","pit_out","track_status","gap_seconds","interval_seconds","best_gap_seconds","gap_basis"}<=set(row)
    assert row["sector1_seconds"] is None  # fixture laps carry no sector times
    assert body["weather"]["samples"]==0 and body["weather"]["latest"] is None
    assert body["track_status"]["latest"] is None and body["race_control"]["messages"]==[]


def test_laps_history_computes_cumulative_gaps_only_when_laps_are_contiguous(monkeypatch):
    rows=[]
    for driver,offset in (("AAA",0.0),("BBB",1.5)):
        for lap in range(1,4):
            rows.append({"Driver":driver,"DriverNumber":1 if driver=="AAA" else 2,"LapNumber":lap,
                         "LapDuration":60.0+offset,"LapTime":pd.to_timedelta(60.0+offset,unit="s"),
                         "Compound":"SOFT","TyreLife":lap,"Stint":1,"IsPitOutLap":False,"Position":1 if driver=="AAA" else 2})
    data={"laps":pd.DataFrame(rows),"drivers":[{"abbreviation":"AAA","number":"1","team":"A"},{"abbreviation":"BBB","number":"2","team":"B"}],
          "colors":{"AAA":"#111111","BBB":"#222222"},"event":"Test GP","year":2024,"session_name":"Race","session_key":7,"weather":pd.DataFrame()}
    monkeypatch.setattr(api,"session_data",lambda *a:data)
    body=client.get("/laps",params={"year":2024,"event":"Test GP","session":"Race"}).json()
    assert body["gap_basis"]=="cumulative_lap_time"
    bbb=[x for x in body["laps"] if x["driver"]=="BBB" and x["lap_number"]==3][0]
    assert abs(bbb["gap_seconds"]-4.5)<1e-9 and abs(bbb["interval_seconds"]-4.5)<1e-9  # 3 laps x 1.5 s
    aaa=[x for x in body["laps"] if x["driver"]=="AAA" and x["lap_number"]==3][0]
    assert aaa["gap_seconds"]==0.0 and aaa["interval_seconds"] is None
