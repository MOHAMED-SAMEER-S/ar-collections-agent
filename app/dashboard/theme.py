"""Premium look for the Streamlit dashboard.

Palette: Forest Green #2D493B · Cream #F3EADB · Coral #FF7F50
Type:    Fraunces (display serif) + Inter (UI) + Noto Naskh Arabic (RTL text)
"""
from __future__ import annotations

import html

FOREST, CREAM, CORAL, INK = "#2D493B", "#F3EADB", "#FF7F50", "#1F3329"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Inter:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;600&display=swap');

:root{--forest:#2D493B;--forest-2:#3A5C4B;--cream:#F3EADB;--paper:#FFFDF8;--sand:#EAE0CC;--line:#E2D6C1;
      --coral:#FF7F50;--coral-ink:#B4461F;--ink:#1F3329;--muted:#5E6F65;}

html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {font-family:'Inter',system-ui,sans-serif;}
.block-container{padding-top:1.6rem;padding-bottom:3rem;max-width:1320px;}

/* hide Streamlit chrome */
/* keep the header (it holds the "expand sidebar" button); hide only the menu / deploy chrome */
[data-testid="stDecoration"], #MainMenu, [data-testid="stMainMenu"], [data-testid="stAppDeployButton"], footer {display:none !important;}
header[data-testid="stHeader"]{background:transparent;}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"]{background:linear-gradient(180deg,#2D493B 0%,#24392F 100%);}
[data-testid="stSidebar"] *{color:var(--cream);}
[data-testid="stSidebar"] .brand{display:flex;align-items:center;gap:12px;margin:4px 0 18px;}
[data-testid="stSidebar"] .mark{width:42px;height:42px;border-radius:12px;background:var(--coral);display:grid;place-items:center;
   font:700 18px 'Fraunces',serif;color:var(--ink) !important;box-shadow:0 6px 18px rgba(0,0,0,.25);}
[data-testid="stSidebar"] .bname{font:600 19px/1.1 'Fraunces',serif;}
[data-testid="stSidebar"] .bsub{font-size:12px;opacity:.7;margin-top:3px;}
[data-testid="stSidebar"] .sect{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.6;margin:18px 0 8px;font-weight:600;}
[data-testid="stSidebar"] .intg{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:10px;
   background:rgba(243,234,219,.06);border:1px solid rgba(243,234,219,.10);margin-bottom:6px;font-size:13px;}
[data-testid="stSidebar"] .pill{font-size:11px;font-weight:700;padding:2px 9px;border-radius:999px;}
[data-testid="stSidebar"] .live{background:rgba(134,239,172,.18);color:#BBF7D0 !important;}
[data-testid="stSidebar"] .mock{background:rgba(255,127,80,.2);color:#FFC3AC !important;}
[data-testid="stSidebar"] button[kind="primary"]{background:var(--coral) !important;background-color:var(--coral) !important;border:none !important;box-shadow:0 8px 22px rgba(255,127,80,.35);}
[data-testid="stSidebar"] button[kind="primary"]:hover{background:#FF946D !important;}
[data-testid="stSidebar"] button[kind="primary"] p{color:var(--ink) !important;font-weight:700;}
[data-testid="stSidebar"] button[kind="secondary"]{background:transparent;border:1px solid rgba(243,234,219,.3);}
[data-testid="stSidebar"] input{color:var(--cream) !important;}
[data-testid="stSidebar"] .foot{font-size:11.5px;opacity:.55;margin-top:22px;line-height:1.5;}

/* ---------- hero ---------- */
.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin:0 0 22px;}
.eyebrow{font-size:11.5px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--coral-ink);}
.hero > div:first-child{flex:1;min-width:0;}
.hero h1{white-space:nowrap;font:600 40px/1.05 'Fraunces',serif;color:var(--forest);margin:6px 0 6px;letter-spacing:-.01em;}
.hero p{color:var(--muted);margin:0;font-size:14.5px;}
.runpill{background:var(--paper);border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:12.5px;color:var(--muted);white-space:nowrap;}
.runpill b{color:var(--forest);}

/* ---------- KPI cards ---------- */
.kgrid{display:grid;grid-template-columns:1.25fr 1fr 1fr 1fr;gap:14px;margin-bottom:14px;}
.kgrid.small{grid-template-columns:repeat(4,1fr);}
.kpi{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:18px 20px;box-shadow:0 1px 0 rgba(31,51,41,.03),0 10px 30px -18px rgba(31,51,41,.25);}
.kpi .lab{font-size:11.5px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);}
.kpi .val{font:600 34px/1.1 'Fraunces',serif;color:var(--forest);margin-top:10px;}
.kpi .val small{font:500 14px 'Inter',sans-serif;color:var(--muted);margin-left:4px;}
.kpi .sub{font-size:12.5px;color:var(--muted);margin-top:6px;}
.kpi.hero-card{background:linear-gradient(140deg,#2D493B,#24392F);border:none;}
.kpi.hero-card .lab{color:rgba(243,234,219,.7);} .kpi.hero-card .val{color:var(--cream);} .kpi.hero-card .sub{color:rgba(243,234,219,.75);}
.kpi.small-card .val{font-size:26px;}
.up{color:#2F7A4B;font-weight:700;} .down{color:var(--coral-ink);font-weight:700;}
.kpi.hero-card .up{color:#BBF7D0;} .kpi.hero-card .down{color:#FFC3AC;}

/* ---------- panels & tables ---------- */
.panel{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:18px 20px;}
[class*="st-key-panel"]{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:18px 20px 8px;}
.ptitle{font:600 19px 'Fraunces',serif !important;color:var(--forest);margin:0 0 4px !important;padding:0 !important;}
.panel h3{font:600 19px 'Fraunces',serif;color:var(--forest);margin:0 0 12px;}
table.lux{width:100%;border-collapse:separate;border-spacing:0;font-size:13.5px;border:none !important;display:table;}
table.lux th, table.lux td{border-left:none !important;border-right:none !important;border-top:none !important;}
table.lux th{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);text-align:left;font-weight:600;
   padding:10px 12px;border-bottom:1px solid var(--line);background:#FBF6EE;}
table.lux td{padding:11px 12px;border-bottom:1px solid #EFE6D6;color:var(--ink);vertical-align:middle;}
table.lux tr:hover td{background:#FBF6EE;}
table.lux td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.lux.wide td:first-child{min-width:220px;}
table.lux{table-layout:auto;max-width:100%;}
.tier{display:inline-block;font-size:11px;font-weight:700;padding:3px 10px;border-radius:999px;text-transform:capitalize;}
.t-critical{background:#FF7F50;color:#1F3329;} .t-high{background:#FFD3C2;color:#8A3414;}
.t-medium{background:#E6DCC6;color:#4A4A2E;} .t-low{background:#DDE8DF;color:#2D493B;}
.bar{height:7px;border-radius:999px;background:#EDE3D1;overflow:hidden;min-width:90px;}
.bar i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#2D493B,#FF7F50);}
.lang{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;background:#EAE0CC;color:var(--forest);}

/* ---------- tabs as segmented control ---------- */
[role="tablist"]{gap:4px;background:var(--sand);padding:5px;border-radius:999px;width:fit-content;border:none !important;}
div:has(> [role="tablist"]){border-bottom:none !important;box-shadow:none !important;}
[data-testid="stTab"]{border-radius:999px;padding:7px 18px !important;height:auto;background:transparent;margin:0 !important;}
[data-testid="stTab"] p{font-size:13.5px !important;font-weight:600;color:var(--muted);}
[data-testid="stTab"][aria-selected="true"]{background:var(--forest) !important;box-shadow:0 6px 16px -6px rgba(45,73,59,.6);}
[data-testid="stTab"][aria-selected="true"] p{color:var(--cream) !important;}
.react-aria-SelectionIndicator{display:none !important;}
[role="tabpanel"]{padding-top:18px;}

/* ---------- approvals ---------- */
[data-testid="stExpander"]{background:var(--paper);border:1px solid var(--line);border-left:4px solid var(--coral);border-radius:16px;
   box-shadow:0 10px 30px -22px rgba(31,51,41,.4);margin-bottom:10px;}
[data-testid="stExpander"] summary p{font-weight:600;color:var(--forest);}
.reason{display:inline-block;background:rgba(255,127,80,.14);color:var(--coral-ink);border:1px solid rgba(255,127,80,.4);
   border-radius:999px;padding:3px 11px;margin:2px 6px 4px 0;font-size:12px;font-weight:600;}
.amt{font:600 26px 'Fraunces',serif;color:var(--forest);white-space:nowrap;}
.meta{font-size:12.5px;color:var(--muted);}

/* ---------- chat ---------- */
.chat{display:flex;flex-direction:column;gap:12px;}
.bubble-row{display:flex;gap:10px;align-items:flex-end;}
.bubble-row.out{flex-direction:row-reverse;}
.av{width:30px;height:30px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;flex:none;}
.out .av{background:var(--forest);color:var(--cream);} .in .av{background:var(--coral);color:var(--ink);}
.bubble{max-width:78%;padding:11px 14px;border-radius:16px;white-space:pre-wrap;font-size:13.5px;line-height:1.5;}
.out .bubble{background:var(--forest);color:var(--cream);border-bottom-right-radius:5px;}
.in .bubble{background:#FFE4D8;color:var(--ink);border-bottom-left-radius:5px;}
.bubble .bm{display:block;font-size:11px;opacity:.7;margin-top:6px;}
.rtl{direction:rtl;text-align:right;font-family:'Noto Naskh Arabic',Tahoma,sans-serif;font-size:14.5px;}

/* widgets on cream */
.stButton button[kind="primary"]{background:var(--forest);border:none;}
.stButton button[kind="primary"]:hover{background:#24392F;}
div[data-baseweb="select"] > div, .stTextArea textarea, .stTextInput input, .stNumberInput input{border-radius:12px !important;}
h2, h3 {font-family:'Fraunces',serif !important;color:var(--forest);}
</style>
"""


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def kpi(label: str, value: str, sub: str = "", *, hero: bool = False, small: bool = False, unit: str = "") -> str:
    cls = "kpi" + (" hero-card" if hero else "") + (" small-card" if small else "")
    unit_html = f"<small>{esc(unit)}</small>" if unit else ""
    return (f'<div class="{cls}"><div class="lab">{esc(label)}</div>'
            f'<div class="val">{value}{unit_html}</div><div class="sub">{sub}</div></div>')


def delta(now: float | None, base: float | None, *, lower_is_better: bool = True, fmt: str = "{:,.1f}") -> str:
    if now is None or base is None:
        return ""
    d = now - base
    if abs(d) < 1e-9:
        return "no change vs baseline"
    good = (d < 0) == lower_is_better
    arrow = "▼" if d < 0 else "▲"
    return f'<span class="{"up" if good else "down"}">{arrow} {fmt.format(abs(d))}</span> vs baseline'
