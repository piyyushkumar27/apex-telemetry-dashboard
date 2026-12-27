import numpy as np
import pandas as pd

from src.analysis.findings import (
    qualifying_attribution, tyre_degradation, strategy_cross_validation,
    findings_markdown, minimal_pdf, FUEL_BURN_BENEFIT_S_PER_LAP, _clean_laps, classify_race_conditions,
)


def telemetry(duration: float, n=101, phase=True):
    distance=np.linspace(0,1000,n);times=np.linspace(0,duration,n);speed=np.linspace(100,250,n)
    frame=pd.DataFrame({"Distance":distance,"SessionTime":pd.to_timedelta(times,unit="s"),"Speed":speed,"Throttle":90.0,"Brake":0.0})
    if phase:
        frame.loc[30:40,"Brake"]=1
        frame.loc[30:40,"Throttle"]=0
    return frame


def test_identical_laps_with_different_distance_scales_align_to_zero_per_segment():
    a=telemetry(91.25,n=117)
    b=a.copy();b["Distance"]=b["Distance"]*1.073+234.0
    out=qualifying_attribution(a,b,official_gap_s=0.0,segments=25)
    assert out["available"]
    assert all(abs(s["delta_s"])<1e-8 for s in out["segments"])
    assert out["alignment"].startswith("each driver's cumulative distance")
    assert [x["segments"] for x in out["sensitivity"]["segment_counts"]]==[15,25,40]


def test_qualifying_waterfall_adds_to_telemetry_gap_and_reports_residual():
    a=telemetry(100);b=telemetry(99)
    result=qualifying_attribution(a,b,official_gap_s=1.4,segments=10,driver1="AAA",driver2="BBB")
    assert result["available"]
    assert len(result["segments"])==10
    assert abs(sum(x["delta_s"] for x in result["segments"])-1.0)<1e-8
    assert abs(result["residual_s"]-.4)<1e-8
    assert {x["phase"] for x in result["segments"]} <= {"braking","cornering","acceleration","unknown"}
    assert result["sample_laps"]=={"driver1":1,"driver2":1}


def _synthetic_laps():
    rows=[]
    # Three independent stints per compound, six+ laps each; known corrected slopes.
    for compound,slope in (("SOFT",.018),("MEDIUM",.030)):
        for k in range(3):
            driver=f"{compound[:1]}{k}"
            for age in range(1,16):
                corrected=90+slope*age+0.002*((age+k)%3)
                observed=corrected-(age-1)*FUEL_BURN_BENEFIT_S_PER_LAP
                rows.append({"Driver":driver,"LapNumber":age,"LapTime":observed,"TyreLife":age,"Compound":compound,"Stint":1,"IsAccurate":True,"Deleted":False,"IsPitOutLap":False,"PitInTime":pd.NaT,"PitOutTime":pd.NaT,"TrackStatus":"1"})
    rows.append({"Driver":"S0","LapNumber":9,"LapTime":float('nan'),"TyreLife":9,"Compound":"SOFT","Stint":1,"IsAccurate":True,"Deleted":False,"IsPitOutLap":False,"PitInTime":pd.NaT,"PitOutTime":pd.NaT,"TrackStatus":"1"})
    return pd.DataFrame(rows)


def test_fuel_corrected_stint_regression_ci_exclusions_and_bootstrap():
    drivers={f"S{i}":{"team":"Team A"} for i in range(3)}|{f"M{i}":{"team":"Team B"} for i in range(3)}
    result=tyre_degradation(_synthetic_laps(),drivers,driver1="S0",driver2="M0")
    assert len(result["stints"])==6
    assert all(x["laps"]==15 and x["standard_error"]>=0 and x["ci95_low"]<=x["slope_s_per_lap"]<=x["ci95_high"] for x in result["stints"])
    soft=np.mean([x["slope_s_per_lap"] for x in result["stints"] if x["compound"]=="SOFT"])
    med=np.mean([x["slope_s_per_lap"] for x in result["stints"] if x["compound"]=="MEDIUM"])
    assert abs(soft-.018)<.002 and abs(med-.030)<.002
    assert result["excluded"]["excluded"]==1
    assert result["compound_comparison"]["available"]
    assert result["compound_comparison"]["n_a"]==result["compound_comparison"]["n_b"]==3


def test_safety_car_and_red_flag_status_laps_are_excluded_and_counted():
    rows=[]
    for i,status in enumerate(['1','4','5','7'],start=1):
        rows.append({"Driver":"D1","LapNumber":i,"LapTime":90.0+i,"TyreLife":i,"Compound":"MEDIUM","Stint":1,"TrackStatus":status})
    clean,counts=_clean_laps(pd.DataFrame(rows))
    assert len(clean)==1 and clean.LapNumber.iloc[0]==1
    assert counts["excluded"]==3
    assert counts["safety-car/red-flag status"]==3


def test_negative_stints_are_flagged_not_used_as_degradation():
    rows=[]
    for age in range(1,16):
        rows.append({"Driver":"NEG","LapNumber":age,"LapTime":92.0-0.050*age,"TyreLife":age,"Compound":"HARD","Stint":1,"IsAccurate":True,"TrackStatus":"1"})
    result=tyre_degradation(pd.DataFrame(rows),{"NEG":{"team":"T"}})
    assert len(result["negative_slope_stints"])==1
    assert result["negative_slope_stints"][0]["slope_interpretation"]=="likely confounded by track evolution, fuel and pace management"
    assert not result["compounds"]
    assert not result["compound_comparison"]["available"]


def test_strategy_conditions_exclude_red_flag_and_mixed_weather_races():
    clean=pd.DataFrame({"TrackStatus":["1"]*20})
    red={"name":"Red flag GP","laps":pd.DataFrame({"TrackStatus":["1","5","1"]}),"track_status":pd.DataFrame({"status":[1,5]}),"weather":pd.DataFrame({"rainfall":[0,0]})}
    mixed={"name":"Mixed GP","laps":clean,"track_status":pd.DataFrame({"status":[1]*20}),"weather":pd.DataFrame({"rainfall":[0,1,0]})}
    tags_red=classify_race_conditions(red);tags_mixed=classify_race_conditions(mixed)
    assert tags_red["red_flag"] is True and tags_mixed["mixed_weather"] is True
    chequered=classify_race_conditions({"laps":clean,"race_control":pd.DataFrame([{"message":"CHEQUERED FLAG","flag":"CHEQUERED"}]),"weather":pd.DataFrame({"rainfall":[0,0]})})
    assert chequered["red_flag"] is False
    out=strategy_cross_validation([red,mixed])
    assert len(out["excluded_races"])==2
    assert all(not r["available"] and r["excluded_from_validation"] for r in out["excluded_races"])


def _race_frame(race_idx):
    rows=[]
    for j in range(3):
        driver=f"D{j}"
        # Vary actual stint count between races; position=1 marks winner.
        stint_count=2 if (race_idx+j)%2==0 else 3
        for stint in range(1,stint_count+1):
            for age in range(1,15):
                lap=(stint-1)*14+age
                rows.append({"Driver":driver,"LapNumber":lap,"LapTime":90+.02*age-.03*(age-1),"TyreLife":age,"Compound":"SOFT","Stint":stint,"Position":1 if j==0 else j+1,"IsAccurate":True,"Deleted":False,"IsPitOutLap":False,"PitInTime":pd.NaT,"PitOutTime":pd.NaT,"TrackStatus":"1"})
    return pd.DataFrame(rows)


def test_strategy_validation_is_leave_one_race_out_and_reports_sample():
    races=[{"name":f"Race {i}","laps":_race_frame(i),"drivers":{}} for i in range(3)]
    out=strategy_cross_validation(races,pit_loss_s=22)
    assert out["races_requested"]==3
    assert out["sample_races"]==3
    assert out["conclusive"] is False
    assert all(r["training_races"]==2 for r in out["races"] if r["available"])
    assert out["minimum_conclusive_races"]==8
    assert out["ci95_low"]<=out["agreement_rate"]<=out["ci95_high"]


def test_report_exports_include_assumptions_and_pdf_header():
    result={"metadata":{"event":"Test GP","year":2024,"source":"OpenF1","qualifying_session":"Qualifying","race_session":"Race","data_laps":8,"fuel_burn_benefit_s_per_lap":.03,"pit_loss_s_per_stop":22,"excluded_laps":{"total":9,"used":8,"excluded":1},"known_limitations":[],"minimums":{}},"qualifying_gap":{"available":False,"reason":"synthetic missing data","sample_laps":{"driver1":1,"driver2":1},"segments":[]},"tyres":{"stints":[],"sample_laps_used":0,"excluded":{"total":9,"used":8,"excluded":1},"minimum_laps_per_stint":6},"strategy":{"available":False,"sample_races":0,"races_requested":3,"takeaway":"no clear conclusion"}}
    md=findings_markdown(result)
    assert "Data and assumptions" in md and "1 / 9" in md and "no clear conclusion" in md
    pdf=minimal_pdf(md)
    assert pdf.startswith(b"%PDF-1.4") and pdf.endswith(b"%%EOF")


def test_fuel_sensitivity_exposes_per_stint_slopes_without_changing_headline():
    """The sweep is a read-only view of the same fits: 0.030 must equal the headline slope."""
    drivers={f"S{i}":{"team":"Team A"} for i in range(3)}|{f"M{i}":{"team":"Team B"} for i in range(3)}
    result=tyre_degradation(_synthetic_laps(),drivers,driver1="S0",driver2="M0")
    sweep=result["fuel_sensitivity"]
    assert [round(x["fuel_burn_benefit_s_per_lap"],3) for x in sweep]==[0.02,0.03,0.04,0.06]
    assert all(len(x["stints"])==len(result["stints"]) for x in sweep)
    assert all({"slope_s_per_lap","ci95_low","ci95_high","confounded_negative_slope"}<=set(s) for s in sweep[0]["stints"])
    default=next(x for x in sweep if abs(x["fuel_burn_benefit_s_per_lap"]-FUEL_BURN_BENEFIT_S_PER_LAP)<1e-12)
    at_default={(s["driver"],s["stint"]):s["slope_s_per_lap"] for s in default["stints"]}
    for fit in result["stints"]:
        assert abs(at_default[(fit["driver"],fit["stint"])]-fit["slope_s_per_lap"])<1e-12
    assert result["fuel_burn_benefit_s_per_lap"]==FUEL_BURN_BENEFIT_S_PER_LAP
