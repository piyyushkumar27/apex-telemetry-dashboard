"""Single source of truth for Apex typography, chart styling and responsive UI."""
import plotly.io as pio
import plotly.graph_objects as go

BG="#090b0f"; PANEL="#141820"; RED="#e10600"; TEXT="#f4f6f8"; MUTED="#9da4ae"
FONT="Barlow Condensed, Arial Narrow, sans-serif"
BODY_FONT="Inter, Arial, sans-serif"
MONO="IBM Plex Mono, Consolas, monospace"
TEMPLATE=go.layout.Template(layout=go.Layout(
    paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=BODY_FONT,color=TEXT,size=12),
    colorway=[RED,"#00d2be","#ffd12e","#1687ff","#a78bfa","#f472b6"],
    hovermode="x unified",
    hoverlabel=dict(bgcolor="#10151d",bordercolor="#343b46",font=dict(family=MONO,color=TEXT)),
    legend=dict(orientation="h",x=0,xanchor="left",y=1.02,yanchor="bottom",font=dict(family=BODY_FONT,size=13),groupclick="togglegroup"),
    xaxis=dict(title=dict(font=dict(family=BODY_FONT,size=13)),tickfont=dict(family=BODY_FONT,size=13),gridcolor="rgba(157,164,174,.12)",zerolinecolor="rgba(157,164,174,.18)",showspikes=True,spikemode="across",spikesnap="cursor",spikethickness=1,spikecolor="rgba(220,226,234,.55)"),
    yaxis=dict(title=dict(font=dict(family=BODY_FONT,size=13)),tickfont=dict(family=BODY_FONT,size=13),gridcolor="rgba(157,164,174,.12)",zerolinecolor="rgba(157,164,174,.18)"),
    margin=dict(l=58,r=22,t=76,b=48)
))
pio.templates["apex"]=TEMPLATE
pio.templates.default="apex"

def rgba_color(color:str,alpha:float)->str:
    """Convert a six-digit hex team color into a Plotly-compatible RGBA string."""
    value=color.lstrip("#")
    if len(value)==6:
        try:
            red,green,blue=(int(value[i:i+2],16) for i in (0,2,4))
            return f"rgba({red},{green},{blue},{max(0,min(1,alpha)):.3f})"
        except ValueError: pass
    return f"rgba(225,6,0,{max(0,min(1,alpha)):.3f})"

CSS="""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800&family=IBM+Plex+Mono:wght@400;600&family=Inter:wght@400;500;600;700&display=swap');
:root{--apex-red:#e10600;--apex-panel:rgba(20,24,32,.88);--apex-line:rgba(164,176,191,.18)}
html,body,[class*="css"]{font-family:Inter,Arial,sans-serif}
.stApp{background:radial-gradient(ellipse at 18% 0%,#20242d 0,#090b0f 54%);color:#f4f6f8}
.stApp:before{content:"";position:fixed;inset:0;pointer-events:none;opacity:.045;background-image:linear-gradient(0deg,transparent 24%,#68717b 25%,transparent 26%),linear-gradient(90deg,transparent 24%,#68717b 25%,transparent 26%);background-size:48px 48px;animation:gridDrift 48s linear infinite}
@keyframes gridDrift{to{background-position:48px 48px}}
@keyframes revealUp{from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:translateY(0)}}
.stPlotlyChart,.driver-tower,[data-testid="stMetric"]{animation:revealUp .42s both;animation-delay:calc(var(--reveal-order,0)*60ms)}
.stPlotlyChart:nth-of-type(2){--reveal-order:1}.stPlotlyChart:nth-of-type(3){--reveal-order:2}.stPlotlyChart:nth-of-type(4){--reveal-order:3}
[data-testid="stMetric"]{background-size:200% 200%;transition:transform .2s ease,box-shadow .2s ease}
.stTabs [data-baseweb="tab-highlight"]{transition:transform .28s cubic-bezier(.2,.8,.2,1),width .28s ease}
.stTabs [data-baseweb="tab-panel"]{animation:revealUp .24s ease both}
.stPlotlyChart .js-plotly-plot{background:transparent!important}
@media(prefers-reduced-motion:reduce){.stApp:before{animation:none}.stPlotlyChart,.driver-tower,[data-testid="stMetric"],.stTabs [data-baseweb="tab-panel"]{animation:none!important}}
.block-container{width:100%;max-width:100%!important;padding:2rem 3rem 2rem!important;box-sizing:border-box}
h1,h2,h3,h4,[data-testid="stMetricLabel"]{font-family:'Barlow Condensed',Arial Narrow,sans-serif!important;text-transform:uppercase;letter-spacing:.045em}
h1{line-height:1.04;overflow-wrap:anywhere}
p,li,label,.stCaption{font-family:Inter,Arial,sans-serif}
[data-testid="stMetricValue"],.timing-value,.mono{font-family:'IBM Plex Mono',Consolas,monospace!important;font-variant-numeric:tabular-nums}
[data-testid="stMetric"]{background:linear-gradient(135deg,rgba(31,37,48,.94),rgba(15,18,25,.94));border:1px solid var(--apex-line);border-left:4px solid var(--apex-red);padding:14px 18px;border-radius:14px;box-shadow:0 12px 34px rgba(0,0,0,.22);transition:transform .18s ease,border-color .18s ease,box-shadow .18s ease}
[data-testid="stMetric"]:hover,.driver-card:hover{transform:translateY(-2px);border-color:rgba(225,6,0,.48);box-shadow:0 14px 38px rgba(0,0,0,.33),0 0 22px rgba(225,6,0,.08)}
div[data-testid="stPlotlyChart"]{width:100%!important;max-width:100%;box-sizing:border-box;padding:16px!important;border:1px solid var(--apex-line);border-radius:14px;background:linear-gradient(145deg,rgba(25,30,40,.82),rgba(12,15,21,.88));box-shadow:0 12px 32px rgba(0,0,0,.18);transition:transform .18s ease,border-color .18s ease,box-shadow .18s ease;overflow:visible}
div[data-testid="stPlotlyChart"]:hover{transform:translateY(-2px);border-color:rgba(164,176,191,.3);box-shadow:0 16px 38px rgba(0,0,0,.28)}
div[data-testid="stPlotlyChart"] iframe{max-width:100%}
.stTabs [data-baseweb="tab-list"]{gap:8px;border-bottom:1px solid rgba(157,164,174,.2);width:100%;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:thin}
.stTabs [data-baseweb="tab"]{font-family:Inter,Arial,sans-serif!important;font-size:15px;font-weight:600;text-transform:none;letter-spacing:0;padding:13px 16px;white-space:nowrap}
.stTabs [data-baseweb="tab"][aria-selected="true"]{color:#fff;border-bottom:3px solid var(--apex-red)}
.stTabs [data-baseweb="tab-highlight"]{background-color:var(--apex-red);height:3px}
section[data-testid="stSidebar"]{background:#101319;border-right:1px solid #313640}
.driver-tower{position:relative;min-height:148px;padding:18px 20px 16px 23px;border:1px solid rgba(164,176,191,.2);border-radius:14px;background:linear-gradient(140deg,rgba(30,36,47,.96),rgba(13,16,22,.97));box-shadow:0 12px 34px rgba(0,0,0,.24);overflow:hidden;transition:transform .18s ease,border-color .18s ease,box-shadow .18s ease;box-sizing:border-box}
.driver-tower:hover{transform:translateY(-2px);border-color:rgba(164,176,191,.36);box-shadow:0 16px 38px rgba(0,0,0,.3)}
.driver-tower:before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--team);box-shadow:0 0 20px color-mix(in srgb,var(--team) 40%,transparent)}
.tower-head{display:flex;align-items:center;justify-content:space-between;gap:12px;color:#aeb6c2;font:700 12px Inter,Arial,sans-serif;text-transform:uppercase;letter-spacing:.11em}
.timing-value{font-size:clamp(1.55rem,3vw,2rem);font-weight:600;letter-spacing:-.04em;color:#fff;line-height:1.35;margin:5px 0 9px}
.tower-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;color:#b6bec9;font:500 12px Inter,Arial,sans-serif}
.tower-foot b{color:#fff;font:600 12px 'IBM Plex Mono',monospace}
.section-gap{height:24px}
@media(max-width:700px){
 .block-container{padding:1rem 1rem 1rem!important}
 .stTabs [data-baseweb="tab-list"]{gap:2px}
 .stTabs [data-baseweb="tab"]{font-size:14px;padding:10px 10px}
 div[data-testid="stPlotlyChart"]{padding:8px!important;border-radius:12px;overflow:hidden}
 .driver-tower{min-height:138px;padding:15px 13px 13px 18px}
 .tower-foot{align-items:flex-start;flex-direction:column;gap:3px}
}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
</style>"""
