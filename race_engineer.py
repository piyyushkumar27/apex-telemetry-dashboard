"""Preparation and offline client renderer for the synchronized race-engineer panel."""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs

CHANNELS=("Speed","Throttle","Brake","X","Y","nGear")

def prepare_engineer_payload(t1: pd.DataFrame, t2: pd.DataFrame, d1: str, d2: str,
                             color1: str, color2: str, corners: pd.DataFrame|None=None,
                             limit: int=600) -> dict:
    """Resample two telemetry traces onto one shared distance axis with finite JSON values."""
    limit=max(2,min(int(limit),600))
    usable=[]
    for f in (t1,t2):
        if "Distance" not in f or f.empty: raise ValueError("Both traces need distance samples")
        usable.append(f.sort_values("Distance").drop_duplicates("Distance"))
    start=max(float(f.Distance.min()) for f in usable); end=min(float(f.Distance.max()) for f in usable)
    if not np.isfinite(start+end) or end<=start: raise ValueError("Telemetry traces have no shared distance range")
    distance=np.linspace(start,end,min(limit,max(2,min(len(f) for f in usable))))
    drivers=[]
    for name,color,frame in zip((d1,d2),(color1,color2),usable):
        values={"name":str(name),"color":str(color)}
        for col in CHANNELS:
            if col not in frame: values[col]=[0.0]*len(distance);continue
            x=pd.to_numeric(frame.Distance,errors="coerce").to_numpy(float)
            y=pd.to_numeric(frame[col],errors="coerce").to_numpy(float)
            mask=np.isfinite(x)&np.isfinite(y)
            if mask.sum()<2: values[col]=[0.0]*len(distance)
            else: values[col]=np.interp(distance,x[mask],y[mask]).round(3).tolist()
        speed=np.maximum(np.asarray(values["Speed"],dtype=float),10)/3.6
        dx=np.diff(distance)
        elapsed=np.r_[0,np.cumsum(dx/np.maximum((speed[:-1]+speed[1:])/2,2.0))]
        values["elapsed"]=elapsed.round(4).tolist()
        drivers.append(values)
    corner_list=[]
    if corners is not None and not corners.empty and "Distance" in corners:
        for _,row in corners.iterrows():
            try:
                x=float(row.Distance); n=int(row.get("Number",0))
                if np.isfinite(x): corner_list.append({"distance":x,"number":n})
            except (TypeError,ValueError): pass
    return {"distance":distance.round(2).tolist(),"drivers":drivers,"corners":corner_list}

def render_engineer(payload: dict, reduce_motion: bool=False) -> str:
    """Return a standalone HTML document with locally bundled Plotly.js and synchronized controls."""
    data=json.dumps(payload,separators=(",",":"),allow_nan=False).replace("</","<\\/")
    js=get_plotlyjs()
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box}}body{{margin:0;background:transparent;color:#eef2f6;font:13px Inter,Arial,sans-serif}}.shell{{padding:14px;border:1px solid #ffffff22;border-radius:16px;background:linear-gradient(145deg,#171c25ee,#0b0e14ee);box-shadow:0 15px 38px #0005}}.top{{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}}button,select,input{{accent-color:#e10600}}button,select{{background:#111720;color:#eef2f6;border:1px solid #38414d;border-radius:8px;padding:8px 12px;font-weight:600}}input[type=range]{{flex:1;min-width:130px}}.speed{{display:flex;gap:5px}}.speed button.active{{border-color:#e10600;color:#fff;box-shadow:0 0 12px #e1060055}}.hud{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px}}.driver{{--c:#e10600;position:relative;padding:12px;border:1px solid color-mix(in srgb,var(--c),transparent 60%);border-radius:12px;background:linear-gradient(120deg,color-mix(in srgb,var(--c),#111720 90%),#0d1118);overflow:hidden}}.row{{display:flex;justify-content:space-between;align-items:center;gap:8px}}.name{{font-weight:800;letter-spacing:.12em;color:var(--c)}}.readout{{font:700 24px 'IBM Plex Mono',Consolas,monospace}}.dial{{height:7px;border-radius:8px;background:#29313b;overflow:hidden;margin:8px 0 5px}}.dial i,.bar i{{display:block;height:100%;background:var(--c);border-radius:inherit;transition:width .05s linear}}.bar{{height:5px;background:#29313b;border-radius:6px;overflow:hidden;margin-top:4px}}.bars{{display:grid;grid-template-columns:1fr 1fr;gap:12px;font-size:11px;color:#aeb6c2}}.gapline{{font:600 13px 'IBM Plex Mono',monospace;text-align:center;padding:6px;color:#dce3ea;display:flex;align-items:center;justify-content:center;gap:16px;flex-wrap:wrap}}.gapline svg{{width:180px;height:28px;overflow:visible}}.plots{{display:grid;grid-template-columns:1.3fr .7fr;gap:10px}}.plot{{min-width:0;border:1px solid #ffffff16;border-radius:10px;overflow:hidden}}#telemetry{{height:410px}}#track{{height:410px}}@media(max-width:680px){{.plots{{grid-template-columns:1fr}}#telemetry{{height:360px}}#track{{height:300px}}.hud{{grid-template-columns:1fr}}}}@media(prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style></head><body><div class="shell"><div class="top"><b>RACE ENGINEER VIEW</b><button id="toggle">▶ Play</button><input id="scrub" type="range" min="0" max="{len(payload['distance'])-1}" value="0"><span id="dist">0 m</span><div class="speed"><button data-rate="0.5">0.5×</button><button class="active" data-rate="1">1×</button><button data-rate="2">2×</button></div></div><div class="hud" id="hud"></div><div class="gapline"><span id="gapText"></span><svg viewBox="0 0 180 28" aria-label="Delta time trace"><path id="gapSpark" fill="none" stroke="#e10600" stroke-width="2"/></svg></div><div class="plots"><div id="telemetry" class="plot"></div><div id="track" class="plot"></div></div></div>
<script>{js}</script><script>
(()=>{{const D={data}, reduced={str(bool(reduce_motion)).lower()},N=D.distance.length, traces=D.drivers, parentStore=()=>{{try{{return window.parent.sessionStorage}}catch(e){{return sessionStorage}}}},store=parentStore();let idx=0,playing=false,rate=1,last=0,raf=0;
try{{idx=Math.max(0,Math.min(N-1,Number(store.getItem('apexEngineerIndex')||0)))}}catch(e){{}}
const el=id=>document.getElementById(id), hud=el('hud');hud.innerHTML=traces.map((d,i)=>`<div class="driver" style="--c:${{d.color}}"><div class="row"><span class="name">${{d.name}}</span><span class="readout" id="spd${{i}}">0 km/h</span></div><div class="dial"><i id="dial${{i}}"></i></div><div class="row"><b>GEAR <span id="gear${{i}}">—</span></b><span id="gap${{i}}">+0.000 s</span></div><div class="bars"><label>THROTTLE<div class="bar"><i id="thr${{i}}"></i></div></label><label>BRAKE<div class="bar"><i id="brk${{i}}"></i></div></label></div></div>`).join('');
const xi=D.distance, series=[];traces.forEach((d,k)=>['Speed','Throttle','Brake'].forEach((c,j)=>{{const y=d[c];series.push({{x:xi,y:y.map((v,i)=>i<=idx?v:null),mode:'lines',connectgaps:false,line:{{color:d.color,width:2.6}},name:`${{d.name}} ${{c}}`,xaxis:'x',yaxis:['y','y2','y3'][j],showlegend:j===0,legendgroup:d.name}});series.push({{x:xi,y:y.map((v,i)=>i>idx?v:null),mode:'lines',connectgaps:false,line:{{color:d.color,width:1.5,dash:'dot'}},opacity:.24,name:`${{d.name}} ${{c}}`,xaxis:'x',yaxis:['y','y2','y3'][j],showlegend:false,hoverinfo:'skip'}})}}));
function vline(x){{return [{{type:'line',xref:'x',yref:'paper',x0:x,x1:x,y0:0,y1:1,line:{{color:'#fff9',width:1.5,dash:'dot'}}}}]}}
const layout={{paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{{color:'#eef2f6',family:'Inter,Arial,sans-serif',size:11}},margin:{{l:48,r:12,t:30,b:35}},grid:{{rows:3,columns:1,pattern:'independent',ygap:.12}},xaxis:{{title:'Distance (m)',domain:[0,1],anchor:'y3',showgrid:false}},yaxis:{{title:'Speed km/h',domain:[.68,1],gridcolor:'#ffffff16'}},xaxis2:{{matches:'x',showticklabels:false}},yaxis2:{{title:'Throttle %',domain:[.35,.62],range:[0,100],gridcolor:'#ffffff16'}},xaxis3:{{matches:'x',showticklabels:false}},yaxis3:{{title:'Brake',domain:[0,.28],range:[0,1.05],tickvals:[0,1],gridcolor:'#ffffff16'}},legend:{{orientation:'h',y:1.12}},shapes:vline(xi[idx])}};
const config={{displayModeBar:false,responsive:true,staticPlot:false}};const ready=[];ready.push(Plotly.newPlot('telemetry',series,layout,config));
const trackTraces=traces.map(d=>({{x:d.X,y:d.Y,mode:'lines',line:{{color:d.color,width:2,opacity:.18}},hoverinfo:'skip',showlegend:false}}));traces.forEach(d=>trackTraces.push({{x:d.X.slice(0,idx+1),y:d.Y.slice(0,idx+1),mode:'lines',line:{{color:d.color,width:5}},opacity:.58,hoverinfo:'skip',showlegend:false}}));D.corners.forEach(c=>{{const i=xi.reduce((a,x,k)=>Math.abs(x-c.distance)<Math.abs(xi[a]-c.distance)?k:a,0);if(i>=0)trackTraces.push({{x:[traces[0].X[i]],y:[traces[0].Y[i]],mode:'text',text:[String(c.number)],textfont:{{color:'#f4f6f8',size:10}},showlegend:false,hoverinfo:'skip'}})}});const markerStart=trackTraces.length;traces.forEach((d,k)=>trackTraces.push({{x:[d.X[idx]],y:[d.Y[idx]],mode:'markers',marker:{{size:15,color:d.color,line:{{color:'#fff',width:2}}}},name:d.name,hovertemplate:d.name+'<extra></extra>'}}));
ready.push(Plotly.newPlot('track',trackTraces,{{paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{{color:'#eef2f6'}},margin:{{l:5,r:5,t:5,b:5}},xaxis:{{visible:false,scaleanchor:'y'}},yaxis:{{visible:false}},showlegend:false}},config));
function draw(){{const x=xi[idx];el('scrub').value=idx;el('dist').textContent=Math.round(x)+' m';traces.forEach((d,k)=>{{const sp=Number(d.Speed[idx])||0,thr=Number(d.Throttle[idx])||0,brk=Number(d.Brake[idx])||0;el('spd'+k).textContent=Math.round(sp)+' km/h';el('dial'+k).style.width=Math.min(100,sp/360*100)+'%';el('gear'+k).textContent=Math.round(Number(d.nGear[idx])||0)||'N';el('thr'+k).style.width=Math.max(0,Math.min(100,thr))+'%';el('brk'+k).style.width=Math.max(0,Math.min(100,brk*100))+'%';const gap=Number(d.elapsed[idx])-Math.min(Number(traces[0].elapsed[idx]),Number(traces[1].elapsed[idx]));el('gap'+k).textContent='+'+Math.abs(gap).toFixed(3)+' s';}});el('gapText').textContent=traces.map(d=>{{const gap=Number(d.elapsed[idx])-Math.min(Number(traces[0].elapsed[idx]),Number(traces[1].elapsed[idx]));return d.name+' +'+Math.abs(gap).toFixed(3)}}).join('  /  ');const gaps=traces[1].elapsed.map((v,i)=>v-traces[0].elapsed[i]).slice(0,idx+1),maxGap=Math.max(.02,...gaps.map(Math.abs));el('gapSpark').setAttribute('stroke',gaps[gaps.length-1]>=0?'#ff3b30':'#20c979');el('gapSpark').setAttribute('d',gaps.map((v,i)=>`${{i?'L':'M'}} ${{(i/Math.max(1,N-1))*180}} ${{14-v/maxGap*12}}`).join(' '));try{{Plotly.relayout('telemetry',{{shapes:vline(x)}}).catch(()=>{{}})}}catch(e){{}}Plotly.restyle('telemetry',{{y:series.map((t,n)=>{{const d=traces[Math.floor(n/6)],ch=['Speed','Throttle','Brake'][Math.floor(n%6/2)];return d[ch].map((v,i)=>(n%2===0?i<=idx:i>idx)?v:null)}})}}).catch(()=>{{}});Plotly.restyle('track',{{x:traces.map(d=>d.X.slice(Math.max(0,idx-34),idx+1)),y:traces.map(d=>d.Y.slice(Math.max(0,idx-34),idx+1))}},traces.map((_,k)=>2+k)).catch(()=>{{}});Plotly.restyle('track',{{x:traces.map(d=>[d.X[idx]]),y:traces.map(d=>[d.Y[idx]])}},traces.map((_,k)=>markerStart+k)).catch(()=>{{}});try{{store.setItem('apexEngineerIndex',String(idx))}}catch(e){{}}}}
function frame(t){{if(!playing)return;if(!last)last=t;if(t-last>17/rate){{idx=(idx+1)%N;draw();last=t}}raf=requestAnimationFrame(frame)}}function setplay(v){{playing=v&&!reduced;el('toggle').textContent=playing?'❚❚ Pause':'▶ Play';if(playing){{last=0;raf=requestAnimationFrame(frame)}}else cancelAnimationFrame(raf)}}
el('toggle').onclick=()=>setplay(!playing);el('scrub').oninput=e=>{{idx=+e.target.value;draw()}};document.querySelectorAll('[data-rate]').forEach(b=>b.onclick=()=>{{rate=+b.dataset.rate;document.querySelectorAll('[data-rate]').forEach(x=>x.classList.toggle('active',x===b))}});
document.addEventListener('keydown',e=>{{if(e.code==='Space'){{e.preventDefault();setplay(!playing)}}if(e.code==='ArrowRight'){{idx=Math.min(N-1,idx+1);draw()}}if(e.code==='ArrowLeft'){{idx=Math.max(0,idx-1);draw()}}}});
['telemetry','track'].forEach(id=>el(id).on('plotly_hover',ev=>{{if(ev.points?.length){{const dist=ev.points[0].x;idx=xi.reduce((best,x,i)=>Math.abs(x-dist)<Math.abs(x-xi[best])?i:best,0);draw()}}}}));Promise.all(ready).then(()=>{{draw();if(reduced)setplay(false)}});
}})();</script></body></html>'''
