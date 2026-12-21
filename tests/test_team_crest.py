import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "web/src/lib/teamCrest.ts"


def generated():
    script = r'''const fs=require('fs');const ts=require(process.cwd()+'/web/node_modules/typescript');const src=fs.readFileSync('web/src/lib/teamCrest.ts','utf8');const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;const m={exports:{}};new Function('exports','require','module',js)(m.exports,require,m);const teams=['Alpha Racing','Beta Motorsport','Gamma Velocity','Delta GP','Unknown team'];const assignments=m.exports.patternAssignments(teams);const ratio=(bg,fg)=>m.exports.contrastRatio(bg,fg);const color='#cc2233',lum=m.exports.relativeLuminance(color),ink=lum>.179?'#000000':'#ffffff';const stripe=m.exports.teamLiveryStripeSvg('Alpha Racing','#cc2233');console.log(JSON.stringify({svg:m.exports.crestSvg('Alpha Racing','#cc2233'),same:m.exports.crestSvg('Alpha Racing','#cc2233')===m.exports.crestSvg('Alpha Racing','#cc2233'),patterns:Object.values(assignments).map(x=>x.signature),ratio:ratio(color,ink),unknown:m.exports.crestSvg('Unknown team',undefined),stripe,stripeAgain:m.exports.teamLiveryStripeSvg('Alpha Racing','#cc2233'),stripeRatio:ratio('#2b2d33','#ff7b6b'),watermarkRatio:ratio('#2b2d33','#f2f4f7')}));'''
    out = subprocess.check_output(["node", "-e", script], cwd=ROOT, text=True)
    return json.loads(out)


def test_team_crest_is_deterministic_and_svg_valid():
    data = generated()
    assert data["same"] is True
    root = ET.fromstring(data["svg"])
    assert root.tag.endswith("svg")
    assert root.attrib["viewBox"] == "0 0 100 100"
    assert ET.fromstring(data["unknown"]).tag.endswith("svg")


def test_same_session_team_patterns_are_distinct():
    signatures = generated()["patterns"]
    assert len(signatures) == len(set(signatures))


def test_crest_monogram_contrast_is_wcag_aa():
    assert generated()["ratio"] >= 4.5


def test_livery_stripe_is_deterministic_and_reuses_crest_pattern_hash():
    data = generated()
    crest = ET.fromstring(data["svg"])
    stripe = ET.fromstring(data["stripe"])
    assert data["stripe"] == data["stripeAgain"]
    assert stripe.attrib["data-pattern"] == crest.attrib["data-pattern"]
    assert stripe.attrib["data-hash"] == crest.attrib["data-hash"]


def test_watermark_and_lap_text_contrast_remains_wcag_aa():
    data = generated()
    assert data["watermarkRatio"] >= 4.5
    assert data["stripeRatio"] >= 4.5
