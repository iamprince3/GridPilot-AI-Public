"""GridPilot AI — data-aware energy intelligence command center.

The UI is intentionally a thin layer over the existing processed summaries and
engineering optimizers. Demo outputs stay labelled as historical or scenario
estimates; user uploads stay in-session until the user explicitly applies a
reviewed mapping.
"""
from __future__ import annotations

from datetime import datetime
from io import StringIO
import hashlib
import html
import json
from pathlib import Path
from typing import Any

try:
    # Streamlit 1.64 uses Arrow for dataframe, data-editor, and chart
    # serialization. Probe the native extension before pandas imports its
    # Arrow-backed accessors so a Windows DLL policy failure is explicit.
    import pyarrow.compute as _pyarrow_compute  # noqa: F401
except ImportError as exc:
    raise ImportError(
        "GridPilot requires pyarrow's native compute extension because "
        "Streamlit uses Arrow for tabular UI serialization. Windows blocked "
        "the DLL in this Python environment; recreate the virtual environment "
        "outside a synced or application-controlled folder, then reinstall "
        "requirements.txt. The original native error is preserved below."
    ) from exc

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import app_services as svc
from src.project_paths import (
    BATTERY_SUMMARY,
    CORRECTED_ENERGY_SUMMARY,
    EV_SUMMARY,
    INTEGRATED_SUMMARY,
    MASTER_SUMMARY,
    VALIDATION_SUMMARY,
    inspect_runtime,
)

PATHS = {
    "energy": CORRECTED_ENERGY_SUMMARY,
    "ev": EV_SUMMARY,
    "battery": BATTERY_SUMMARY,
    "integrated": INTEGRATED_SUMMARY,
    "validation": VALIDATION_SUMMARY,
    "master": MASTER_SUMMARY,
}

COLORS = {
    "cyan": "#4bd8e8",
    "blue": "#6f9cf7",
    "violet": "#a78bfa",
    "green": "#55d89b",
    "amber": "#f6bd60",
    "red": "#f27676",
    "ink": "#eef4ff",
    "muted": "#9ba9c4",
    "line": "rgba(161,182,218,.18)",
}
NAV = [
    "Overview",
    "Data Center",
    "Analytics",
    "Energy Flow",
    "EV Optimizer",
    "Battery Intelligence",
    "Optimization",
    "What-If",
    "AI Insights",
    "Reports",
]


def js(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def source() -> dict[str, dict[str, Any]]:
    return {key: js(path) for key, path in PATHS.items()}


def mp(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def n(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def g(data: Any, *keys: str, default: float = 0.0) -> float:
    mapping = mp(data)
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return n(mapping[key], default)
    return default


def rec(data: dict[str, Any], name: str) -> dict[str, Any]:
    if name == "Portfolio":
        return mp(data.get("portfolio"))
    societies = data.get("societies", {})
    if isinstance(societies, dict):
        return mp(societies.get(name))
    if isinstance(societies, list):
        return next((mp(item) for item in societies if isinstance(item, dict) and (item.get("society_id") == name or item.get("id") == name)), {})
    return {}


def names(*sources: dict[str, Any]) -> list[str]:
    result: set[str] = set()
    for data in sources:
        societies = data.get("societies", {})
        if isinstance(societies, dict):
            result.update(str(key) for key in societies)
        elif isinstance(societies, list):
            result.update(str(item.get("society_id") or item.get("id")) for item in societies if isinstance(item, dict) and (item.get("society_id") or item.get("id")))
    return sorted(result)


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def md(value: str) -> None:
    st.markdown(value, unsafe_allow_html=True)


def fmt_energy(value: Any) -> str:
    if value is None:
        return "—"
    value = n(value)
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.2f} GWh"
    if abs(value) >= 1_000:
        return f"{value / 1_000:,.2f} MWh"
    return f"{value:,.1f} kWh"


def fmt_inr(value: Any) -> str:
    return "—" if value is None else f"₹{n(value):,.0f}"


def fmt_pct(value: Any, digits: int = 1) -> str:
    return "—" if value is None else f"{n(value):,.{digits}f}%"


def fmt_kw(value: Any) -> str:
    return "—" if value is None else f"{n(value):,.1f} kW"


def fmt_num(value: Any, digits: int = 1) -> str:
    return "—" if value is None else f"{n(value):,.{digits}f}"


def icon(label: str) -> str:
    return f"<span class='icon-mark'>{esc(label[:1].upper())}</span>"


def css() -> None:
    md(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root{--ink:#eef4ff;--muted:#9ba9c4;--panel:#111a2b;--panel2:#0d1524;--line:rgba(161,182,218,.18);--cyan:#4bd8e8;--green:#55d89b;--amber:#f6bd60;--red:#f27676;--violet:#a78bfa}
@keyframes gp-page-enter{from{opacity:0;transform:translate3d(0,10px,0);filter:blur(2px)}to{opacity:1;transform:translate3d(0,0,0);filter:blur(0)}}
@keyframes gp-grid-drift{from{background-position:0 0}to{background-position:56px 56px}}
@keyframes gp-ambient-pulse{0%,100%{opacity:.28;transform:scale(1)}50%{opacity:.5;transform:scale(1.04)}}
@keyframes gp-flow-pulse{0%,100%{opacity:.55;transform:translateX(0)}50%{opacity:1;transform:translateX(3px)}}
@keyframes gp-flow-particle{0%{opacity:0;transform:translateX(-9px)}20%{opacity:1}80%{opacity:1}100%{opacity:0;transform:translateX(9px)}}
@keyframes gp-value-in{from{opacity:.25;transform:translateY(5px);filter:blur(1px)}to{opacity:1;transform:translateY(0);filter:blur(0)}}
@keyframes gp-surface-in{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
@keyframes gp-battery-flow{from{background-position:0 0}to{background-position:0 24px}}
.stApp{position:relative;min-height:100dvh;overflow-x:hidden;background:#070c16;color:var(--ink);font-family:'DM Sans',Segoe UI,sans-serif}.stApp:before{content:'';position:fixed;inset:0;pointer-events:none;background:radial-gradient(circle at 84% 0%,rgba(55,89,150,.16),transparent 30%),radial-gradient(circle at 0% 0%,rgba(22,112,132,.11),transparent 24%);animation:gp-ambient-pulse 12s ease-in-out infinite}.stApp:after{content:'';position:fixed;inset:0;pointer-events:none;opacity:.08;background-image:linear-gradient(rgba(75,216,232,.18) 1px,transparent 1px),linear-gradient(90deg,rgba(75,216,232,.18) 1px,transparent 1px);background-size:56px 56px;mask-image:linear-gradient(to bottom,rgba(0,0,0,.85),transparent 78%);animation:gp-grid-drift 30s linear infinite}.block-container{position:relative;z-index:1;animation:gp-page-enter .34s cubic-bezier(.2,.75,.25,1) both}
.block-container{max-width:1500px;padding:1.35rem 2.5rem 4rem}.stSidebar{background:#0a111e;transition:width .3s ease}.stSidebar>div:first-child{background:#0b1321;border-right:1px solid var(--line)}.stSidebar [data-testid="stRadio"] label{transition:background .22s ease,color .22s ease,transform .22s ease,border-color .22s ease;border-left:2px solid transparent;border-radius:7px;padding:.18rem .35rem}.stSidebar [data-testid="stRadio"] label:hover{background:rgba(75,216,232,.08);border-left-color:rgba(75,216,232,.55);transform:translateX(2px)}.stSidebar [data-testid="stRadio"] label:has(input:checked){background:rgba(75,216,232,.12);border-left-color:var(--cyan);color:var(--ink);box-shadow:inset 8px 0 18px rgba(75,216,232,.035)}
h1,h2,h3{font-family:'Space Grotesk',sans-serif!important;color:var(--ink)!important;letter-spacing:-.035em}h1{font-size:2.45rem!important;line-height:1.06!important}h2{font-size:1.55rem!important;margin:.15rem 0 .35rem!important}h3{font-size:1.08rem!important}.stCaption,.subtle{color:var(--muted)!important;font-size:.78rem}.brand{display:flex;align-items:center;gap:11px;margin:0 0 1.7rem}.brand-name{font:700 1.05rem 'Space Grotesk';letter-spacing:-.025em}.brand-sub{font-size:.68rem;color:var(--muted);margin-top:2px}.bolt{display:grid;place-items:center;width:38px;height:38px;border:1px solid rgba(75,216,232,.45);color:var(--cyan);background:rgba(75,216,232,.10);font:700 1.18rem 'Space Grotesk'}
.eyebrow{color:var(--cyan);font-size:.69rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase}.section{margin:1.5rem 0 .8rem}.section h2{margin-top:.22rem!important}.section p{color:var(--muted);margin:.15rem 0 0;font-size:.86rem}.topbar{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;margin-bottom:1.1rem}.topbar p{color:var(--muted);margin:.3rem 0 0}.source-badge{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line);padding:7px 10px;color:#dbe7fa;font-size:.72rem;background:rgba(255,255,255,.035);white-space:nowrap}.source-dot{width:7px;height:7px;border-radius:50%;background:var(--cyan);display:inline-block}.source-dot.sim{background:var(--violet)}.source-dot.warn{background:var(--amber)}
.panel{border:1px solid var(--line);background:linear-gradient(145deg,rgba(20,31,51,.94),rgba(10,17,29,.96));padding:1.05rem 1.15rem;border-radius:12px;box-shadow:0 18px 45px rgba(0,0,0,.12);transition:transform .25s ease,border-color .25s ease,box-shadow .25s ease;animation:gp-surface-in .36s ease both}.panel:hover{border-color:rgba(75,216,232,.28);box-shadow:0 20px 50px rgba(0,0,0,.18);transform:translateY(-1px)}.panel.flat{background:rgba(255,255,255,.025);box-shadow:none}.panel-title{font:600 .86rem 'Space Grotesk';color:#dfe9fa}.panel-head{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;margin-bottom:.7rem}.card-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.75rem}.metric{min-height:118px;border:1px solid var(--line);background:rgba(17,27,45,.9);padding:1rem;border-radius:11px;transition:transform .22s ease,border-color .22s ease,background .22s ease;animation:gp-surface-in .4s ease both}.metric:hover{border-color:rgba(75,216,232,.45);background:rgba(20,34,56,.95);transform:translateY(-2px) scale(1.01)}.metric-label{display:flex;align-items:center;justify-content:space-between;color:var(--muted);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;font-weight:700}.metric-label i{width:7px;height:7px;border-radius:50%;background:var(--cyan);transition:transform .22s ease,box-shadow .22s ease}.metric:hover .metric-label i{transform:scale(1.35);box-shadow:0 0 12px currentColor}.metric-value{font:700 1.65rem 'Space Grotesk';letter-spacing:-.06em;color:var(--ink);margin-top:1rem;animation:gp-value-in .4s ease both}.metric-detail{font-size:.72rem;color:var(--muted);margin-top:.3rem;line-height:1.35}.note{border:1px solid var(--line);border-left:3px solid var(--cyan);padding:.7rem .85rem;background:rgba(75,216,232,.06);color:#c7d6eb;font-size:.78rem;line-height:1.45;margin:.65rem 0 1rem;animation:gp-surface-in .3s ease both}.note.sim{border-left-color:var(--violet);background:rgba(167,139,250,.07)}.note.warn{border-left-color:var(--amber);background:rgba(246,189,96,.07)}.note.error{border-left-color:var(--red);background:rgba(242,118,118,.06)}
.hero{min-height:82vh;display:grid;place-items:center}.hero-grid{width:min(1120px,100%);display:grid;grid-template-columns:1.18fr .82fr;gap:3rem;align-items:center}.hero h1{font-size:4rem!important;max-width:760px}.hero h1 span{color:var(--cyan)}.hero p{color:#abbad1;font-size:1.03rem;line-height:1.7;max-width:680px}.hero-kicker{display:flex;align-items:center;gap:.6rem;margin-bottom:1rem}.hero-kicker .rule{width:30px;height:1px;background:var(--cyan)}.hero-card{border:1px solid var(--line);background:linear-gradient(145deg,#14233bdd,#0c1423ed);padding:1.45rem;border-radius:14px}.step{display:flex;gap:.8rem;padding:.85rem 0;border-bottom:1px solid var(--line)}.step:last-child{border-bottom:0}.step-no{font:700 .74rem 'Space Grotesk';color:var(--cyan);min-width:26px}.step b{font-size:.84rem}.step span{display:block;color:var(--muted);font-size:.73rem;margin-top:.18rem;line-height:1.4}.icon-mark{display:inline-grid;place-items:center;width:28px;height:28px;border:1px solid rgba(75,216,232,.38);color:var(--cyan);font:700 .73rem 'Space Grotesk';margin-right:.42rem}.feature-row{display:grid;grid-template-columns:repeat(3,1fr);gap:.7rem;margin-top:2rem}.feature{border-top:1px solid var(--line);padding-top:.85rem;color:#cdd8e9;font-size:.77rem}.feature b{display:block;color:var(--ink);font-size:.83rem;margin-bottom:.25rem}.signed{border:1px solid var(--line);padding:.75rem .8rem;background:rgba(255,255,255,.025);margin-top:1.3rem}.signed-label{font-size:.63rem;text-transform:uppercase;letter-spacing:.09em;color:var(--muted)}.signed b{display:block;margin-top:.28rem;font:600 .82rem 'Space Grotesk'}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:.55rem;align-items:center;margin-top:.7rem}.flow-node{border:1px solid var(--line);background:rgba(255,255,255,.035);padding:.85rem .55rem;text-align:center;min-height:88px;transition:transform .25s ease,border-color .25s ease,background .25s ease;animation:gp-surface-in .42s ease both}.flow-node:hover{transform:translateY(-3px);border-color:rgba(75,216,232,.5);background:rgba(75,216,232,.07)}.flow-node .flow-icon{color:var(--cyan);font:700 1rem 'Space Grotesk';transition:transform .25s ease,text-shadow .25s ease}.flow-node:hover .flow-icon{transform:scale(1.12);text-shadow:0 0 16px rgba(75,216,232,.65)}.flow-node small{display:block;color:var(--muted);font-size:.66rem;text-transform:uppercase;letter-spacing:.08em;margin-top:.38rem}.flow-node b{display:block;font:600 .8rem 'Space Grotesk';margin-top:.2rem}.flow-arrow{text-align:center;color:var(--cyan);font-size:1.15rem;position:relative;animation:gp-flow-pulse 1.8s ease-in-out infinite}.flow-arrow:after{content:'•';position:absolute;left:50%;top:50%;color:#fff;font-size:.75rem;line-height:1;animation:gp-flow-particle 1.8s ease-in-out infinite}.insight{border-left:2px solid var(--green);padding:.55rem .7rem;background:rgba(85,216,155,.045);margin:.55rem 0;animation:gp-surface-in .42s ease both;transition:transform .22s ease,background .22s ease}.insight:hover{transform:translateX(3px);background:rgba(85,216,155,.08)}.insight b{font-size:.78rem}.insight p{color:#bdcbe0;font-size:.74rem;line-height:1.45;margin:.22rem 0 0}.check{display:flex;justify-content:space-between;gap:1rem;padding:.62rem 0;border-bottom:1px solid var(--line);font-size:.77rem;color:#c7d4e7}.check:last-child{border-bottom:0}.pass{color:var(--green)}.fail{color:var(--red)}.warn-text{color:var(--amber)}.empty{padding:2rem;text-align:center;border:1px dashed rgba(161,182,218,.3);color:var(--muted);background:rgba(255,255,255,.02);animation:gp-surface-in .35s ease both}
.stButton>button{border-radius:7px;border:1px solid rgba(75,216,232,.35);background:rgba(75,216,232,.10);color:#e8f7ff;font-weight:600;min-height:2.45rem;transition:transform .18s ease,box-shadow .22s ease,border-color .22s ease,background .22s ease}.stButton>button:hover{border-color:var(--cyan);background:rgba(75,216,232,.17);color:#fff;transform:translateY(-1px);box-shadow:0 7px 18px rgba(75,216,232,.12)}.stButton>button:active{transform:translateY(1px) scale(.985)}.stButton>button:focus-visible,.stDownloadButton>button:focus-visible,input:focus-visible,textarea:focus-visible{outline:2px solid var(--cyan)!important;outline-offset:2px}.stButton>button:disabled{opacity:.5;cursor:not-allowed;transform:none;box-shadow:none}.stButton>button[kind="primary"]{background:var(--cyan);border-color:var(--cyan);color:#07121a}.stDownloadButton>button{width:100%;border-radius:7px;transition:transform .18s ease,box-shadow .22s ease}.stDownloadButton>button:hover{transform:translateY(-1px);box-shadow:0 7px 18px rgba(75,216,232,.12)}.stTextInput input,.stTextArea textarea,.stNumberInput input{background:#0b1423!important;color:var(--ink)!important;border:1px solid var(--line)!important;border-radius:7px!important;transition:border-color .2s ease,box-shadow .2s ease}.stTextInput input:focus,.stTextArea textarea:focus,.stNumberInput input:focus{border-color:rgba(75,216,232,.7)!important;box-shadow:0 0 0 3px rgba(75,216,232,.1)!important}.stSelectbox>div>div,.stMultiSelect>div>div{background:#0b1423!important;border-color:var(--line)!important}.stTabs [data-baseweb="tab-list"]{gap:1.1rem;border-bottom:1px solid var(--line)}.stTabs [data-baseweb="tab"]{color:var(--muted);font-size:.78rem;transition:color .2s ease,transform .2s ease}.stTabs [data-baseweb="tab"]:hover{color:var(--ink);transform:translateY(-1px)}.stTabs [aria-selected="true"]{color:var(--cyan)!important}.stDataFrame{border:1px solid var(--line)}.stAlert{border-radius:7px}.stSlider>div>div>div{color:var(--cyan)}
@media (prefers-reduced-motion: reduce){*,*::before,*::after{animation-duration:.001ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.001ms!important}.stApp:after{animation:none}}
.battery-visual{display:flex;align-items:center;gap:1.2rem;border:1px solid var(--line);background:rgba(255,255,255,.025);padding:1rem 1.15rem;margin:.75rem 0 1rem;animation:gp-surface-in .42s ease both}.battery-stage{position:relative;width:82px;height:142px;padding-right:8px}.battery-shell{position:absolute;inset:0 8px 0 0;border:2px solid rgba(75,216,232,.62);border-radius:9px;padding:4px;overflow:hidden;background:rgba(7,12,22,.8);box-shadow:inset 0 0 18px rgba(75,216,232,.08)}.battery-terminal{position:absolute;right:0;top:42%;width:9px;height:18%;border-radius:0 3px 3px 0;background:rgba(75,216,232,.65)}.battery-fill{position:absolute;left:4px;right:4px;bottom:4px;border-radius:4px;background:linear-gradient(180deg,rgba(75,216,232,.95),rgba(85,216,155,.78));transition:height .65s cubic-bezier(.2,.75,.25,1);animation:gp-battery-flow 2.4s linear infinite;background-size:100% 24px;box-shadow:0 0 18px rgba(75,216,232,.24)}.battery-fill:after{content:'';position:absolute;inset:0;background:linear-gradient(180deg,rgba(255,255,255,.26),transparent 35%);pointer-events:none}.battery-reading{font:700 1.5rem 'Space Grotesk';color:var(--ink);letter-spacing:-.05em}.battery-meta{color:var(--muted);font-size:.75rem;line-height:1.5}.battery-status{display:inline-flex;align-items:center;gap:.4rem;color:var(--green);font-size:.68rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700}.battery-status i{width:6px;height:6px;border-radius:50%;background:var(--green);box-shadow:0 0 10px rgba(85,216,155,.65);animation:gp-ambient-pulse 2.2s ease-in-out infinite}
@media(max-width:1000px){.block-container{padding:1rem 1rem 3rem}.hero-grid{grid-template-columns:1fr;gap:1.6rem}.hero h1{font-size:3rem!important}.card-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.flow{grid-template-columns:1fr}.flow-arrow{transform:rotate(90deg)}}
@media(max-width:620px){.topbar{display:block}.source-badge{margin-top:.7rem}.hero h1{font-size:2.45rem!important}.feature-row{grid-template-columns:1fr}.card-grid{grid-template-columns:1fr}.metric-value{font-size:1.45rem}}
/* Lightweight 3D system: depth is CSS-driven so the Streamlit app stays responsive and dependency-free. */
@keyframes gp-scene-enter{from{opacity:0;transform:translateY(14px) rotateX(4deg) scale(.985)}to{opacity:1;transform:translateY(0) rotateX(0) scale(1)}}
@keyframes gp-scene-breathe{0%,100%{transform:translate(-50%,-50%) translateZ(46px) rotateX(3deg) rotateY(-3deg) scale(1)}50%{transform:translate(-50%,-50%) translateZ(58px) rotateX(0deg) rotateY(3deg) scale(1.03)}}
@keyframes gp-orbit-slow{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
@keyframes gp-orbit-reverse{from{transform:rotate(360deg)}to{transform:rotate(0deg)}}
@keyframes gp-depth-pulse{0%,100%{opacity:.45;transform:scale(.92)}50%{opacity:.9;transform:scale(1.08)}}
@keyframes gp-link-flow{from{background-position:0 0}to{background-position:38px 0}}
.topbar-right{display:flex;align-items:center;gap:.8rem}.topbar-orbit{position:relative;width:52px;height:52px;border:1px solid rgba(75,216,232,.22);border-radius:50%;perspective:240px;transform-style:preserve-3d;box-shadow:inset 0 0 22px rgba(75,216,232,.08),0 10px 24px rgba(0,0,0,.16);animation:gp-depth-pulse 4.8s ease-in-out infinite}.topbar-orbit:before,.topbar-orbit:after{content:'';position:absolute;inset:8px;border:1px solid rgba(111,156,247,.38);border-radius:50%;transform:rotateX(64deg) rotateY(14deg);animation:gp-orbit-slow 9s linear infinite}.topbar-orbit:after{inset:13px;border-color:rgba(85,216,155,.42);transform:rotateX(64deg) rotateY(-26deg);animation-name:gp-orbit-reverse;animation-duration:7s}.orbit-core{position:absolute;left:50%;top:50%;width:15px;height:15px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff 0 8%,var(--cyan) 32%,#207689 100%);box-shadow:0 0 20px rgba(75,216,232,.75);transform:translate(-50%,-50%) translateZ(26px)}
.panel,.metric,.hero-card,.signed,.battery-visual,.flow-node{transform-style:preserve-3d}.panel{position:relative;overflow:hidden}.panel:before,.hero-card:before{content:'';position:absolute;inset:0;pointer-events:none;background:linear-gradient(120deg,rgba(255,255,255,.08),transparent 22%,transparent 74%,rgba(75,216,232,.035));opacity:.65;transform:translateZ(1px)}.panel:hover{transform:translateY(-2px) rotateX(.35deg)}.metric{position:relative;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,.12),inset 0 1px 0 rgba(255,255,255,.035)}.metric:before{content:'';position:absolute;right:-22px;top:-28px;width:86px;height:86px;border:1px solid rgba(75,216,232,.12);border-radius:50%;transform:translateZ(14px);box-shadow:0 0 0 11px rgba(75,216,232,.025),0 0 0 22px rgba(75,216,232,.018)}.metric-value,.metric-label,.metric-detail{position:relative;z-index:1}.metric:hover{transform:translateY(-4px) rotateX(1deg) rotateY(-.7deg)}.hero-card{perspective:1000px;box-shadow:18px 24px 55px rgba(0,0,0,.25),inset 0 1px 0 rgba(255,255,255,.06)}.hero-card:hover{transform:translateY(-4px) rotateX(1deg) rotateY(-1deg);box-shadow:22px 30px 65px rgba(0,0,0,.32),inset 0 1px 0 rgba(255,255,255,.08)}.bolt{position:relative;transform-style:preserve-3d;box-shadow:7px 8px 0 rgba(18,65,80,.55),0 0 26px rgba(75,216,232,.12)}.bolt:after{content:'';position:absolute;inset:4px;border:1px solid rgba(255,255,255,.22);transform:translateZ(7px);pointer-events:none}.flow-deck{position:relative;perspective:1100px;transform-style:preserve-3d;min-height:132px;padding:.25rem .1rem .8rem}.flow-deck:after{content:'';position:absolute;left:2%;right:2%;bottom:.15rem;height:22px;background:linear-gradient(90deg,transparent,rgba(75,216,232,.09),transparent);filter:blur(10px);transform:rotateX(70deg) translateZ(-12px);pointer-events:none}.flow{position:relative;z-index:1;transform:rotateX(4deg) translateZ(14px);transform-style:preserve-3d}.flow-node{box-shadow:0 15px 22px rgba(0,0,0,.18),inset 0 1px 0 rgba(255,255,255,.05);background:linear-gradient(145deg,rgba(32,48,75,.78),rgba(10,18,31,.92))}.flow-node:hover{transform:translateY(-6px) translateZ(15px) rotateX(-2deg) rotateY(-1deg);box-shadow:0 22px 30px rgba(0,0,0,.28),0 0 18px rgba(75,216,232,.08)}.flow-arrow{transform:translateZ(20px)}.scene-3d{position:relative;min-height:350px;overflow:hidden;border:1px solid rgba(161,182,218,.2);border-radius:18px;background:radial-gradient(circle at 50% 44%,rgba(75,216,232,.13),transparent 20%),linear-gradient(145deg,#152642 0%,#0d182c 42%,#080f1c 100%);box-shadow:24px 30px 60px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.07);perspective:1100px;transform-style:preserve-3d;animation:gp-scene-enter .56s cubic-bezier(.2,.75,.25,1) both;isolation:isolate}.scene-3d:before{content:'';position:absolute;inset:0;background:radial-gradient(circle at 20% 20%,rgba(111,156,247,.14),transparent 26%),radial-gradient(circle at 86% 74%,rgba(85,216,155,.12),transparent 24%);pointer-events:none}.scene-3d:after{content:'';position:absolute;left:-8%;right:-8%;bottom:-48%;height:75%;background-image:linear-gradient(rgba(75,216,232,.14) 1px,transparent 1px),linear-gradient(90deg,rgba(75,216,232,.14) 1px,transparent 1px);background-size:34px 34px;transform:rotateX(67deg) translateZ(-16px);transform-origin:center top;opacity:.32;mask-image:linear-gradient(to bottom,transparent,#000 25%,#000 78%,transparent);pointer-events:none}.scene-3d.compact{min-height:300px}.scene-legend{position:absolute;left:1.1rem;top:1rem;z-index:5}.scene-legend b{display:block;color:var(--ink);font:600 .86rem 'Space Grotesk';letter-spacing:-.02em}.scene-legend span{display:block;margin-top:.18rem;color:var(--muted);font-size:.68rem}.scene-grid{position:absolute;inset:0;transform-style:preserve-3d}.scene-core{position:absolute;left:50%;top:52%;width:132px;height:132px;border-radius:50%;display:grid;place-items:center;text-align:center;color:#ecfbff;background:radial-gradient(circle at 38% 28%,#67ecf6 0 5%,#1b6f83 23%,#0a2334 65%,#07121f 100%);border:1px solid rgba(126,241,247,.7);box-shadow:0 0 0 12px rgba(75,216,232,.06),0 0 0 26px rgba(75,216,232,.035),0 0 38px rgba(75,216,232,.4),inset -12px -15px 22px rgba(0,0,0,.48);transform-style:preserve-3d;transform:translate(-50%,-50%) translateZ(46px);animation:gp-scene-breathe 7s ease-in-out infinite;z-index:4}.scene-core:before{content:'';position:absolute;inset:-22px;border:1px solid rgba(75,216,232,.34);border-radius:50%;transform:rotateX(68deg) rotateZ(12deg);animation:gp-orbit-slow 13s linear infinite}.scene-core:after{content:'';position:absolute;inset:-35px;border:1px dashed rgba(167,139,250,.24);border-radius:50%;transform:rotateY(68deg) rotateZ(-18deg);animation:gp-orbit-reverse 18s linear infinite}.scene-core b{font:700 1rem 'Space Grotesk';letter-spacing:.06em}.scene-core small{display:block;color:#aeeef3;font-size:.58rem;letter-spacing:.13em;text-transform:uppercase;margin-top:.2rem}.scene-node{position:absolute;z-index:6;width:148px;min-height:64px;padding:.62rem .68rem;display:flex;align-items:center;gap:.55rem;border:1px solid rgba(161,182,218,.22);border-radius:12px;background:linear-gradient(145deg,rgba(27,44,70,.94),rgba(8,16,29,.94));box-shadow:12px 17px 24px rgba(0,0,0,.25),inset 0 1px 0 rgba(255,255,255,.06);transform:translateZ(24px);transform-style:preserve-3d;transition:transform .28s ease,border-color .28s ease,box-shadow .28s ease;animation:gp-surface-in .5s ease both;animation-delay:var(--delay,0s)}.scene-node:hover{transform:translateZ(52px) translateY(-5px) rotateX(2deg) rotateY(-2deg);border-color:rgba(75,216,232,.62);box-shadow:18px 24px 32px rgba(0,0,0,.34),0 0 22px rgba(75,216,232,.12)}.scene-node.solar{left:7%;top:20%}.scene-node.load{left:35%;top:8%}.scene-node.ev{right:7%;top:21%}.scene-node.battery{left:13%;bottom:15%}.scene-node.grid{right:12%;bottom:13%}.node-icon{display:grid;place-items:center;flex:none;width:30px;height:30px;border:1px solid rgba(75,216,232,.38);border-radius:9px;color:var(--cyan);font:700 .8rem 'Space Grotesk';background:rgba(75,216,232,.08);transform:translateZ(11px);box-shadow:0 5px 10px rgba(0,0,0,.2)}.scene-node.ev .node-icon{color:var(--green);border-color:rgba(85,216,155,.38);background:rgba(85,216,155,.08)}.scene-node.battery .node-icon{color:var(--violet);border-color:rgba(167,139,250,.38);background:rgba(167,139,250,.08)}.scene-node.grid .node-icon{color:var(--amber);border-color:rgba(246,189,96,.38);background:rgba(246,189,96,.08)}.node-copy{min-width:0;transform:translateZ(8px)}.node-copy span,.node-copy small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.node-copy span{color:#cbd9ec;font-size:.62rem;text-transform:uppercase;letter-spacing:.06em}.node-copy b{display:block;margin-top:.18rem;color:var(--ink);font:600 .82rem 'Space Grotesk'}.node-copy small{margin-top:.1rem;color:var(--muted);font-size:.58rem}.scene-link{position:absolute;z-index:2;height:2px;background:repeating-linear-gradient(90deg,rgba(75,216,232,.75) 0 7px,transparent 7px 15px);background-size:30px 100%;box-shadow:0 0 9px rgba(75,216,232,.28);transform-origin:left center;animation:gp-link-flow 2.6s linear infinite;opacity:.75}.scene-link.a{left:22%;top:37%;width:29%;transform:rotate(13deg)}.scene-link.b{left:46%;top:24%;width:19%;transform:rotate(26deg)}.scene-link.c{left:23%;top:65%;width:28%;transform:rotate(-14deg)}.scene-link.d{left:53%;top:66%;width:20%;transform:rotate(12deg)}.scene-floor{position:absolute;left:26%;right:26%;bottom:8%;height:18px;border-radius:50%;background:rgba(75,216,232,.13);filter:blur(9px);transform:rotateX(72deg) translateZ(-8px);pointer-events:none}.scene-meta{position:absolute;right:1rem;bottom:.85rem;z-index:5;color:#aabbd4;font-size:.62rem;letter-spacing:.05em;text-transform:uppercase}.scene-meta i{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--cyan);margin-right:.35rem;box-shadow:0 0 10px rgba(75,216,232,.7)}.landing-scene{margin:-.3rem -.3rem 1.1rem;transform:translateZ(12px)}.landing-scene .scene-3d{min-height:248px;border-radius:12px}.landing-scene .scene-node{scale:.82}.landing-scene .scene-core{scale:.78}
@media (hover:none){.panel:hover,.metric:hover,.hero-card:hover,.flow-node:hover,.scene-node:hover{transform:none}.scene-3d{perspective:none}.scene-node{transform:none}}
@media(max-width:1000px){.scene-3d{min-height:330px}.scene-node{scale:.92}.scene-node.load{left:32%}.scene-node.ev{right:4%}.scene-node.battery{left:6%}.scene-node.grid{right:6%}}
@media(max-width:620px){.topbar-right{justify-content:space-between;margin-top:.75rem}.topbar-orbit{width:44px;height:44px}.scene-3d,.scene-3d.compact{min-height:470px}.scene-node{width:142px;scale:.9}.scene-node.solar{left:4%;top:18%}.scene-node.load{right:4%;left:auto;top:18%}.scene-node.ev{left:4%;right:auto;top:57%}.scene-node.battery{left:auto;right:4%;bottom:14%}.scene-node.grid{left:50%;right:auto;bottom:3%;transform:translateX(-50%)}.scene-core{top:40%;scale:.82}.scene-link{display:none}.scene-legend{left:.8rem;top:.8rem}.scene-meta{left:.8rem;right:auto;bottom:.7rem}}
</style>
"""
    )


def heading(eyebrow: str, title: str, description: str = "") -> None:
    md(f"<div class='section'><div class='eyebrow'>{esc(eyebrow)}</div><h2>{esc(title)}</h2><p>{esc(description)}</p></div>")


def panel_title(title: str, subtitle: str = "") -> None:
    md(f"<div class='panel-head'><div><div class='panel-title'>{esc(title)}</div>{f"<div class='subtle'>{esc(subtitle)}</div>" if subtitle else ""}</div></div>")


def metric(label: str, value: str, detail: str, tone: str = "cyan") -> None:
    color = COLORS.get(tone, COLORS["cyan"])
    md(f"<div class='metric'><div class='metric-label'>{esc(label)}<i style='background:{color}'></i></div><div class='metric-value'>{esc(value)}</div><div class='metric-detail'>{esc(detail)}</div></div>")


def note(text: str, kind: str = "") -> None:
    md(f"<div class='note {kind}'>{esc(text)}</div>")


def figstyle(fig: go.Figure, height: int = 330) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": COLORS["muted"], "family": "DM Sans,Segoe UI"},
        margin={"l": 8, "r": 8, "t": 42, "b": 8},
        legend={"orientation": "h", "y": 1.13, "x": 0},
        hoverlabel={"bgcolor": "#101b2c", "font": {"color": COLORS["ink"]}},
        transition={"duration": 420, "easing": "cubic-in-out"},
        uirevision="gridpilot-workspace",
    )
    fig.update_xaxes(gridcolor=COLORS["line"], zerolinecolor=COLORS["line"])
    fig.update_yaxes(gridcolor=COLORS["line"], zerolinecolor=COLORS["line"])
    return fig


def comparison_chart(title: str, label: str, baseline: float, scenario: float, unit: str = "") -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=["Historical baseline", "Scenario"], y=[baseline, scenario], marker_color=[COLORS["muted"], COLORS["cyan"]], text=[f"{baseline:,.1f}{unit}", f"{scenario:,.1f}{unit}"], textposition="outside", cliponaxis=False)
    fig.update_layout(title=title, showlegend=False, yaxis_title=unit or None, yaxis_rangemode="tozero")
    return figstyle(fig, 280)


def init_state() -> None:
    defaults: dict[str, Any] = {
        "workspace_started": False,
        "show_onboarding": False,
        "user_name": "",
        "user_contact": "",
        "use_case": "Complete Energy System",
        "source_mode": "demo",
        "current_page": "Overview",
        "selected_property": "Portfolio",
        "raw_frame": None,
        "frame": None,
        "uploaded_meta": {},
        "mapping_rows": [],
        "preview_quality": None,
        "quality": None,
        "summary": None,
        "upload_signature": None,
        "import_history": [],
        "ev_scenario": None,
        "battery_scenario": None,
        "integrated_scenario": None,
        "qa_history": [],
        "manual_draft": None,
        "manual_fields": [],
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def set_demo() -> None:
    st.session_state.update(workspace_started=True, show_onboarding=False, source_mode="demo", current_page="Overview", selected_property="Portfolio", frame=None, summary=None, quality=None, raw_frame=None, ev_scenario=None, battery_scenario=None, integrated_scenario=None)


def set_page(page: str) -> None:
    st.session_state.current_page = page


def store_raw_frame(frame: pd.DataFrame, metadata: dict[str, Any]) -> None:
    raw = frame.copy()
    mapping = svc.detect_column_mapping(raw.columns)
    preview = svc.apply_mapping(raw, mapping)
    st.session_state.raw_frame = raw
    st.session_state.uploaded_meta = metadata
    st.session_state.mapping_rows = mapping
    st.session_state.preview_quality = svc.validate_frame(preview)
    st.session_state.source_mode = "pending_upload"
    st.session_state.frame = None
    st.session_state.summary = None
    st.session_state.quality = None
    st.session_state.ev_scenario = None
    st.session_state.battery_scenario = None
    st.session_state.integrated_scenario = None


def capture_upload(uploaded: Any) -> None:
    if uploaded is None:
        return
    payload = uploaded.getvalue()
    signature = hashlib.sha256(payload).hexdigest()
    if signature == st.session_state.upload_signature:
        return
    try:
        raw, metadata = svc.read_uploaded_file(payload, uploaded.name)
        metadata["bytes"] = len(payload)
        store_raw_frame(raw, metadata)
        st.session_state.upload_signature = signature
        st.session_state.import_history.insert(0, {"filename": uploaded.name, "format": metadata["format"], "rows": len(raw), "status": "Awaiting mapping review", "time": datetime.now().strftime("%d %b %Y, %H:%M")})
    except Exception as error:  # convert parser failures into an understandable UI message
        st.session_state.upload_error = str(error)


def apply_reviewed_mapping(mapping_df: pd.DataFrame) -> None:
    if st.session_state.raw_frame is None:
        return
    rows = mapping_df.fillna("Ignore").to_dict("records")
    frame = svc.apply_mapping(st.session_state.raw_frame, rows)
    quality = svc.validate_frame(frame)
    st.session_state.mapping_rows = rows
    st.session_state.frame = frame
    st.session_state.quality = quality
    st.session_state.summary = svc.calculate_summary(frame, st.session_state.uploaded_meta.get("filename", "Uploaded dataset"))
    st.session_state.source_mode = "uploaded"
    st.session_state.workspace_started = True
    st.session_state.current_page = "Overview"
    st.session_state.user_name = st.session_state.user_name or "Energy operator"
    if st.session_state.import_history:
        st.session_state.import_history[0]["status"] = "Mapped and validated"


def activate_manual(frame: pd.DataFrame, label: str = "Manual entry") -> None:
    frame = svc.prepare_frame(frame)
    st.session_state.raw_frame = frame.copy()
    st.session_state.frame = frame
    st.session_state.uploaded_meta = {"filename": label, "format": "Manual", "sheet": None, "sheets": []}
    st.session_state.quality = svc.validate_frame(frame)
    st.session_state.summary = svc.calculate_summary(frame, label)
    st.session_state.source_mode = "manual"
    st.session_state.workspace_started = True
    st.session_state.current_page = "Overview"
    st.session_state.user_name = st.session_state.user_name or "Energy operator"
    st.session_state.import_history.insert(0, {"filename": label, "format": "Manual", "rows": len(frame), "status": "Mapped and validated", "time": datetime.now().strftime("%d %b %Y, %H:%M")})


def active_summary(data: dict[str, Any]) -> dict[str, Any]:
    if st.session_state.source_mode in {"uploaded", "manual"} and st.session_state.summary:
        return st.session_state.summary
    summary = dict(rec(data["energy"], st.session_state.selected_property))
    summary.setdefault("interval_minutes", 15)
    return summary


def demo_quality(data: dict[str, Any], property_name: str) -> dict[str, Any]:
    validation = data.get("validation", {})
    if property_name == "Portfolio":
        return {"rows": validation.get("total_rows", 0), "quality_score": validation.get("average_quality_score", 0), "missing_cells": 0, "timestamp_gaps": 0, "duplicate_timestamps": 0, "issues": [], "status": "ready"}
    for item in validation.get("societies", []):
        if item.get("society_id") == property_name:
            return {"rows": item.get("rows", 0), "quality_score": item.get("quality_score", 0), "missing_cells": item.get("missing_cells", 0), "timestamp_gaps": item.get("timestamp_gaps", 0), "duplicate_timestamps": item.get("duplicate_timestamps", 0), "issues": [], "status": "ready"}
    return {"rows": 0, "quality_score": 0, "missing_cells": 0, "timestamp_gaps": 0, "duplicate_timestamps": 0, "issues": [], "status": "empty"}


def active_quality(data: dict[str, Any]) -> dict[str, Any]:
    if st.session_state.source_mode in {"uploaded", "manual"} and st.session_state.quality:
        return st.session_state.quality
    if st.session_state.source_mode == "pending_upload" and st.session_state.preview_quality:
        return st.session_state.preview_quality
    return demo_quality(data, st.session_state.selected_property)


def source_descriptor() -> tuple[str, str, str]:
    mode = st.session_state.source_mode
    if mode == "demo":
        return "Demo / Historical Dataset", "historical processed records; not live telemetry", "sim"
    if mode == "manual":
        return "Manual / Calculated Dataset", "calculated from the reviewed in-session table", ""
    if mode == "pending_upload":
        return "Upload / Mapping Review", "source file is not analyzed until mapping is applied", "warn"
    filename = st.session_state.uploaded_meta.get("filename", "Uploaded dataset")
    return f"Uploaded / Calculated Dataset · {filename}", "calculated from the reviewed mapping; not a live connection", ""


def source_badge() -> str:
    label, detail, tone = source_descriptor()
    return f"<div title='{esc(detail)}' class='source-badge'><span class='source-dot {tone}'></span>{esc(label)}</div>"


def topbar(title: str, subtitle: str) -> None:
    label, detail, tone = source_descriptor()
    md(f"<div class='topbar'><div><div class='eyebrow'>GRIDPILOT AI · ENERGY WORKSPACE</div><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div><div class='topbar-right'>{source_badge()}<div class='topbar-orbit' role='img' aria-label='3D workspace depth indicator'><span class='orbit-core'></span></div></div></div>")
    if st.session_state.source_mode == "demo":
        note("Demo / Historical Dataset — figures are processed historical aggregates. Optimization pages show counterfactual scenarios, not guaranteed savings.")
    elif st.session_state.source_mode == "pending_upload":
        note("Review the suggested mapping in Data Center before using this file for analysis.", "warn")
    else:
        note(f"{detail.capitalize()}. Calculated values and scenario estimates remain traceable to this workspace.")


def flow_html(summary: dict[str, Any]) -> str:
    energy = mp(summary.get("energy_kWh"))
    nodes = [
        ("S", "Solar generation", fmt_energy(energy.get("solar_generation"))),
        ("L", "Building load", fmt_energy(energy.get("building_load"))),
        ("E", "EV charging", fmt_energy(energy.get("EV_charging"))),
        ("B", "Battery movement", fmt_energy(n(energy.get("battery_charge")) + n(energy.get("battery_discharge")))),
        ("G", "Grid import", fmt_energy(energy.get("grid_import"))),
    ]
    chunks: list[str] = []
    for index, (letter, label, value) in enumerate(nodes):
        chunks.append(f"<div class='flow-node'><div class='flow-icon'>{letter}</div><small>{esc(label)}</small><b>{esc(value)}</b></div>")
        if index < len(nodes) - 1:
            chunks.append("<div class='flow-arrow'>→</div>")
    return "<div class='flow-deck'><div class='flow'>" + "".join(chunks) + "</div></div>"


def energy_scene_html(summary: dict[str, Any], compact: bool = False) -> str:
    """Render a lightweight CSS 3D system view over existing calculated aggregates."""
    energy = mp(summary.get("energy_kWh"))
    nodes = [
        ("solar", "S", "Solar generation", fmt_energy(energy.get("solar_generation")), "Calculated"),
        ("load", "L", "Building load", fmt_energy(energy.get("building_load")), "Calculated"),
        ("ev", "E", "EV charging", fmt_energy(energy.get("EV_charging")), "Calculated"),
        ("battery", "B", "Battery movement", fmt_energy(n(energy.get("battery_charge")) + n(energy.get("battery_discharge"))), "Aggregate"),
        ("grid", "G", "Grid import", fmt_energy(energy.get("grid_import")), "Calculated"),
    ]
    node_html = "".join(
        f"<div class='scene-node {kind}' style='--delay:{index * .06:.2f}s'><div class='node-icon'>{esc(letter)}</div><div class='node-copy'><span>{esc(label)}</span><b>{esc(value)}</b><small>{esc(basis)}</small></div></div>"
        for index, (kind, letter, label, value, basis) in enumerate(nodes)
    )
    scene_class = "scene-3d compact" if compact else "scene-3d"
    return (
        f"<div class='{scene_class}' role='img' aria-label='3D energy system view using calculated aggregate values'>"
        "<div class='scene-legend'><b>Energy system view</b><span>Spatial map over the active workspace summary</span></div>"
        "<div class='scene-grid'>"
        "<div class='scene-link a'></div><div class='scene-link b'></div><div class='scene-link c'></div><div class='scene-link d'></div>"
        f"{node_html}"
        "<div class='scene-core'><div><b>GRIDPILOT</b><small>ENERGY SYSTEM</small></div></div><div class='scene-floor'></div>"
        "</div><div class='scene-meta'><i></i>Calculated aggregates · not live telemetry</div></div>"
    )


def battery_visual(soc: Any, context: str) -> str:
    """Render observed SOC as an animated visual; never imply live battery telemetry."""
    observed = None if soc is None else max(0.0, min(100.0, n(soc)))
    fill = f"{observed:.1f}" if observed is not None else "0"
    reading = fmt_pct(observed) if observed is not None else "—"
    status = "Observed value" if observed is not None else "No SOC value mapped"
    return (
        "<div class='battery-visual' role='img' aria-label='Battery state of charge visual'>"
        f"<div class='battery-stage'><div class='battery-shell'><div class='battery-fill' style='height:{fill}%'></div></div><div class='battery-terminal'></div></div>"
        f"<div><div class='battery-status'><i></i>{esc(status)}</div><div class='battery-reading'>{esc(reading)}</div><div class='battery-meta'>{esc(context)}<br>Animated display of the calculated SOC summary; not live telemetry.</div></div>"
        "</div>"
    )


def render_kpis(summary: dict[str, Any]) -> None:
    energy = mp(summary.get("energy_kWh"))
    demand = mp(summary.get("demand_kW"))
    kpi = mp(summary.get("corrected_KPIs"))
    items = [
        ("TOTAL SITE ENERGY", fmt_energy(energy.get("total_site_load")), "Building load + EV charging", "cyan"),
        ("SOLAR CONTRIBUTION", fmt_pct(kpi.get("solar_contribution_to_site_load_pct")), "Share of calculated site load", "green"),
        ("GRID DEPENDENCY", fmt_pct(kpi.get("operational_grid_dependency_pct")), "After battery charging", "amber"),
        ("PEAK SITE LOAD", fmt_kw(demand.get("peak_total_site_load")), "Observed maximum in source", "violet"),
        ("EV ENERGY", fmt_energy(energy.get("EV_charging")), "Charging load in source", "cyan"),
        ("ENERGY COST", fmt_inr(kpi.get("estimated_grid_cost_INR")), "Calculated from tariff × import", "amber"),
        ("CO₂ EMISSIONS", f"{n(kpi.get('total_CO2_emissions_kg')):,.0f} kg" if kpi.get("total_CO2_emissions_kg") is not None else "—", "Source field or unavailable", "green"),
        ("DATA RECORDS", f"{n(summary.get('record_count')):,.0f}", f"{fmt_num(summary.get('interval_minutes'), 0)}-minute inferred interval", "violet"),
    ]
    for row_start in range(0, len(items), 4):
        for column, item in zip(st.columns(4), items[row_start:row_start + 4]):
            with column:
                metric(*item)


def insight_cards(summary: dict[str, Any]) -> None:
    with st.container(border=True):
        panel_title("What this means", "Engineering calculations first; explanation second")
        for insight in svc.insight_text(summary):
            md(f"<div class='insight'><b>{esc(insight['title'])}</b><p>{esc(insight['body'])}</p></div>")


def timeseries_for_demo(property_name: str, metric_name: str, resolution: str) -> pd.DataFrame:
    if metric_name != "Total site load":
        return svc.demo_timeseries(property_name, metric_name, resolution)
    building = svc.demo_timeseries(property_name, "Building load", resolution).rename(columns={"value": "building"})
    ev = svc.demo_timeseries(property_name, "EV charging", resolution).rename(columns={"value": "ev"})
    if building.empty and ev.empty:
        return pd.DataFrame(columns=["Timestamp", "value"])
    merged = pd.merge(building, ev, on="Timestamp", how="outer").fillna(0).sort_values("Timestamp")
    merged["value"] = merged["building"] + merged["ev"]
    return merged[["Timestamp", "value"]]


def render_overview(data: dict[str, Any]) -> None:
    summary = active_summary(data)
    title_name = st.session_state.user_name or "Energy operator"
    property_name = st.session_state.selected_property if st.session_state.source_mode == "demo" else "your workspace"
    topbar(f"Namaskar, {title_name}", f"A decision-ready view of {property_name}'s energy behavior.")
    render_kpis(summary)
    heading("COMMAND CENTER", "See where energy goes", "The flow is a decision lens over the calculated totals, not a live electrical circuit.")
    md(energy_scene_html(summary))
    a, b = st.columns([1.4, .85])
    with a:
        st.markdown(f"<div class='panel'>{flow_html(summary)}</div>", unsafe_allow_html=True)
        metric_name = "Total site load"
        series = timeseries_for_demo(st.session_state.selected_property, metric_name, "Daily") if st.session_state.source_mode == "demo" else svc.timeseries(st.session_state.frame, metric_name, "Daily")
        if not series.empty:
            fig = go.Figure(go.Scatter(x=series["Timestamp"], y=series["value"], mode="lines", line={"color": COLORS["cyan"], "width": 2}, fill="tozeroy", fillcolor="rgba(75,216,232,.08)", name="Site load"))
            fig.update_layout(title="Daily site-load profile", yaxis_title="kWh"); st.plotly_chart(figstyle(fig, 280), width="stretch")
        else:
            md("<div class='empty'>A timestamped series will appear after you upload or map time-series data.</div>")
    with b:
        insight_cards(summary)
        with st.container(border=True):
            panel_title("Next best action")
            st.write("Use the Data Center to review mappings, then run the scenario engine only when the required telemetry is present.")
            if st.button("Review data readiness", key="overview_data", width="stretch"):
                set_page("Data Center"); st.rerun()
    heading("WORKSPACE SHORTCUTS", "Move from understanding to decisions", "Each view has a clear data basis and a next step.")
    cols = st.columns(4)
    shortcuts = [("Data Center", "Import, map and validate"), ("Analytics", "Explore the time series"), ("Optimization", "Compare current vs scenario"), ("Reports", "Export the decision context")]
    for col, (page, text) in zip(cols, shortcuts):
        with col:
            if st.button(page, key=f"shortcut_{page}", width="stretch"):
                set_page(page); st.rerun()
            st.caption(text)


def render_analytics(data: dict[str, Any]) -> None:
    topbar("Analytics", "Interrogate the signals that explain energy behavior.")
    is_demo = st.session_state.source_mode == "demo"
    metrics = ["Total site load", "Building load", "Solar generation", "Grid import", "Grid export", "EV charging", "Battery SOC", "Tariff", "CO₂ emissions"]
    resolutions = ["Daily", "Monthly"] if is_demo else ["15 min", "Hourly", "Daily", "Monthly"]
    a, b, c = st.columns(3)
    with a: metric_name = st.selectbox("Metric", metrics, key="analytics_metric")
    with b: resolution = st.selectbox("Time resolution", resolutions, key="analytics_resolution")
    with c: property_label = st.selectbox("Property", [st.session_state.selected_property] if not is_demo else ["Portfolio", *names(data["energy"])], index=0, key="analytics_property")
    if is_demo:
        series = timeseries_for_demo(property_label, metric_name, resolution)
    else:
        series = svc.timeseries(st.session_state.frame, metric_name, resolution)
    heading("DATA-AWARE CHART", f"{metric_name} over time", "Only mapped values are plotted; no chart is generated from placeholder numbers.")
    if series.empty:
        md("<div class='empty'>No timestamped values are available for this metric at the selected resolution.</div>")
    else:
        line_color = COLORS["violet"] if metric_name in {"Battery SOC", "Tariff"} else COLORS["cyan"]
        fig = go.Figure(go.Scatter(x=series["Timestamp"], y=series["value"], mode="lines", line={"color": line_color, "width": 2}, name=metric_name))
        fig.update_layout(title=f"{metric_name} · {resolution}", yaxis_title="Value")
        st.plotly_chart(figstyle(fig, 420), width="stretch")
        st.caption(f"{len(series):,} plotted points. Aggregation is {('mean' if metric_name in {'Battery SOC','Tariff'} else 'sum')} at the selected resolution; source interval is preserved in the workspace metadata.")
    summary = active_summary(data); kpi = mp(summary.get("corrected_KPIs")); a, b, c, d = st.columns(4)
    for col, item in zip([a, b, c, d], [("Solar contribution", fmt_pct(kpi.get("solar_contribution_to_site_load_pct"))), ("Grid dependency", fmt_pct(kpi.get("operational_grid_dependency_pct"))), ("Solar utilization", fmt_pct(kpi.get("solar_utilization_pct"))), ("Peak site load", fmt_kw(mp(summary.get("demand_kW")).get("peak_total_site_load")))]):
        with col: metric(item[0], item[1], "Calculated from current workspace", "green" if "Solar" in item[0] else "cyan")


def render_energy_flow(data: dict[str, Any]) -> None:
    summary = active_summary(data)
    topbar("Energy Flow", "Translate aggregate energy into an understandable system view.")
    heading("ENERGY MAP", "Where supply meets demand", "The diagram uses calculated totals and makes the data basis visible.")
    md(energy_scene_html(summary, compact=True))
    st.markdown(f"<div class='panel'>{flow_html(summary)}</div>", unsafe_allow_html=True)
    a, b = st.columns([1.1, .9])
    energy, kpi = mp(summary.get("energy_kWh")), mp(summary.get("corrected_KPIs"))
    with a:
        labels = ["Building load", "EV charging", "Solar generation", "Grid import", "Battery charge", "Battery discharge"]
        values = [g(energy, "building_load"), g(energy, "EV_charging"), g(energy, "solar_generation"), g(energy, "grid_import"), g(energy, "battery_charge"), g(energy, "battery_discharge")]
        colors = [COLORS["blue"], COLORS["cyan"], COLORS["green"], COLORS["amber"], COLORS["violet"], COLORS["violet"]]
        fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors, text=[fmt_energy(v) for v in values], textposition="outside", cliponaxis=False)); fig.update_layout(title="Calculated energy components", yaxis_title="kWh", showlegend=False); st.plotly_chart(figstyle(fig, 350), width="stretch")
    with b:
        with st.container(border=True):
            panel_title("Interpretation", "Signals for the next decision")
            rows = [("Site load", fmt_energy(energy.get("total_site_load"))), ("Solar contribution", fmt_pct(kpi.get("solar_contribution_to_site_load_pct"))), ("Grid dependency", fmt_pct(kpi.get("operational_grid_dependency_pct"))), ("EV share", fmt_pct(kpi.get("EV_share_of_site_load_pct"))), ("Solar utilization", fmt_pct(kpi.get("solar_utilization_pct")))]
            for label, value in rows: md(f"<div class='check'><span>{esc(label)}</span><b>{esc(value)}</b></div>")
    note("A physical dispatch trace is not claimed here. The existing project stores aggregate engineering outputs, so GridPilot shows those totals rather than inventing interval-level power-flow paths.")


def render_data_upload(data: dict[str, Any]) -> None:
    topbar("Data Center", "Bring data in, review what GridPilot understood, and only then analyze it.")
    tabs = st.tabs(["Overview", "Upload", "Manual entry", "Table", "Quality", "Mapping", "Import history"])
    with tabs[0]:
        q = active_quality(data)
        heading("DATA READINESS", "Your energy data workspace", "The source file stays unchanged; mapping and calculated summaries are held in this session.")
        a, b, c, d = st.columns(4)
        for col, item in zip([a, b, c, d], [("RECORDS", f"{n(q.get('rows')):,.0f}", "Rows reviewed", "cyan"), ("QUALITY SCORE", fmt_pct(q.get("quality_score"), 1), "Data integrity indicator", "green"), ("MISSING CELLS", f"{n(q.get('missing_cells')):,.0f}", "Across mapped fields", "amber"), ("TIMELINE GAPS", f"{n(q.get('timestamp_gaps')):,.0f}", "Detected intervals", "violet")]):
            with col: metric(*item)
        if st.session_state.source_mode == "demo":
            note("You are viewing the bundled Demo / Historical Dataset. Select Upload or Manual entry to create your own workspace.")
        elif st.session_state.source_mode == "pending_upload":
            note("The file has been read and suggested mappings are ready. Continue to Mapping, review every target, then apply the mapping.", "warn")
        else:
            note("This workspace contains user-provided or manually entered data. Calculated results are not written back to the source file.")
        if st.button("Use bundled demo dataset", key="data_demo", width="stretch"):
            set_demo(); st.rerun()
    with tabs[1]:
        heading("UPLOAD DATA", "Drop a CSV or XLSX file", "GridPilot detects headers, timestamps and likely fields before you approve the mapping.")
        uploaded = st.file_uploader("Choose an energy file", type=["csv", "xlsx", "xls"], key="workspace_file", help="The upload is processed in this session and does not overwrite project data.")
        if uploaded is not None:
            capture_upload(uploaded)
        if st.session_state.get("upload_error"):
            note(st.session_state.upload_error, "error")
        if st.session_state.raw_frame is not None:
            meta = st.session_state.uploaded_meta
            a, b, c = st.columns(3)
            with a: metric("FILE", meta.get("filename", "Uploaded file"), meta.get("format", ""), "cyan")
            with b: metric("RAW ROWS", f"{len(st.session_state.raw_frame):,.0f}", f"{len(st.session_state.raw_frame.columns)} source columns", "violet")
            with c: metric("SUGGESTED FIELDS", f"{sum(row.get('target') != 'Ignore' for row in st.session_state.mapping_rows):,.0f}", "Review before applying", "green")
            st.dataframe(st.session_state.raw_frame.head(12), width="stretch", hide_index=True)
            note("Next step: open Mapping, correct any low-confidence or duplicate targets, then apply the reviewed mapping.")
        else:
            md("<div class='empty'>No file in this session yet. CSV and XLSX files are supported.</div>")
    with tabs[2]:
        render_manual_entry()
    with tabs[3]:
        heading("TABLE", "Inspect the records behind the charts", "Use search and row limits to keep large datasets responsive.")
        if st.session_state.source_mode in {"uploaded", "manual"} and st.session_state.frame is not None:
            frame = st.session_state.frame
        else:
            frame = svc.demo_preview(st.session_state.selected_property, 240)
        if frame is None or frame.empty:
            md("<div class='empty'>No records are available for preview.</div>")
        else:
            search = st.text_input("Search visible values", key="table_search", placeholder="e.g. Society_A, 2024-01")
            shown = frame
            if search.strip():
                mask = shown.astype(str).apply(lambda column: column.str.contains(search, case=False, na=False)).any(axis=1)
                shown = shown[mask]
            st.dataframe(shown.head(500), width="stretch", hide_index=True)
            st.download_button("Download visible table as CSV", shown.to_csv(index=False).encode("utf-8"), "gridpilot_data_preview.csv", "text/csv", width="stretch")
    with tabs[4]:
        render_quality(data)
    with tabs[5]:
        render_mapping()
    with tabs[6]:
        heading("IMPORT HISTORY", "What has entered this workspace", "Session history only; source files are not copied into the repository.")
        if st.session_state.import_history:
            st.dataframe(pd.DataFrame(st.session_state.import_history), width="stretch", hide_index=True)
        else:
            md("<div class='empty'>No user import has been applied in this session.</div>")


def render_manual_entry() -> None:
    heading("MANUAL ENTRY", "Start with the signals you actually have", "The table is intentionally compact; optional fields unlock more intelligence.")
    labels = {key: f"{info['label']} · {info['unit']}" for key, info in svc.FIELD_CATALOG.items() if key not in {"Society_ID", "Data_Status", "Grid_Net_kW"}}
    default_keys = st.session_state.manual_fields or ["Building_Load_kW", "Solar_Generation_kW", "Grid_Import_kW", "EV_Charging_kW", "Tariff_INR_per_kWh"]
    selected_labels = st.multiselect("What data do you have?", list(labels.values()), default=[labels[key] for key in default_keys if key in labels], key="manual_field_picker")
    selected = [key for key, label in labels.items() if label in selected_labels]
    row_count = st.number_input("Rows to start with", min_value=2, max_value=500, value=8, step=1, key="manual_row_count")
    signature = tuple(["Timestamp", *selected, int(row_count)])
    if st.session_state.manual_draft is None or st.session_state.get("manual_signature") != signature:
        st.session_state.manual_draft = svc.manual_template(selected, int(row_count))
        st.session_state.manual_signature = signature
        st.session_state.manual_fields = selected
    edited = st.data_editor(st.session_state.manual_draft, num_rows="dynamic", width="stretch", hide_index=True, key="manual_editor")
    st.session_state.manual_draft = edited
    a, b = st.columns(2)
    with a:
        if st.button("Analyze this table", key="analyze_manual", type="primary", width="stretch"):
            activate_manual(edited, "Manual entry"); st.success("Manual data is validated and ready in the workspace."); st.rerun()
    with b:
        if st.button("Clear manual table", key="clear_manual", width="stretch"):
            st.session_state.manual_draft = None; st.rerun()
    st.caption("You can also paste a spreadsheet in the Upload tab by copying it to a CSV file first; the reviewed mapping protects the original column names.")


def render_quality(data: dict[str, Any]) -> None:
    q = active_quality(data)
    heading("DATA QUALITY", "Know what is trustworthy before analysis", "Scores describe data integrity, not energy performance.")
    a, b, c, d = st.columns(4)
    for col, item in zip([a, b, c, d], [("OVERALL SCORE", fmt_pct(q.get("quality_score"), 1), "Integrity indicator", "green"), ("INVALID TIMESTAMPS", f"{n(q.get('invalid_timestamps')):,.0f}", "Needs review", "red"), ("DUPLICATES", f"{n(q.get('duplicate_timestamps')):,.0f}", "Potential double counts", "amber"), ("GRID WARNINGS", f"{n(q.get('grid_balance_warnings')):,.0f}", "Sign/rounding check", "violet")]):
        with col: metric(*item)
    issues = q.get("issues", [])
    if not issues:
        md("<div class='panel'><div class='check'><span>No detected issues in the current quality report.</span><b class='pass'>✓ Ready</b></div></div>")
    else:
        for index, issue in enumerate(issues):
            severity = issue.get("severity", "warning")
            label = f"{'!' if severity == 'error' else '△'} {issue.get('label')} · {n(issue.get('count')):,.0f} records"
            with st.expander(label, expanded=index == 0):
                st.write(issue.get("description", ""))
                st.caption(f"Suggested next step: {issue.get('action', '')}")
                key = issue.get("key", "")
                if st.session_state.frame is not None and key.startswith("missing_"):
                    field = key.removeprefix("missing_")
                    if field in st.session_state.frame.columns:
                        st.dataframe(st.session_state.frame[st.session_state.frame[field].isna()].head(50), width="stretch", hide_index=True)
                if key == "grid_balance" and st.session_state.frame is not None and {"Grid_Import_kW", "Grid_Export_kW"}.issubset(st.session_state.frame.columns):
                    if st.button("Fix derived Grid Net values", key=f"fix_grid_{index}"):
                        frame = st.session_state.frame.copy(); frame["Grid_Net_kW"] = frame["Grid_Import_kW"] - frame["Grid_Export_kW"]; activate_manual(frame, st.session_state.uploaded_meta.get("filename", "Corrected workspace")); st.rerun()
    issue_csv = pd.DataFrame(issues).to_csv(index=False).encode("utf-8") if issues else b"issue,count\n"
    st.download_button("Download validation issues", issue_csv, "gridpilot_validation_issues.csv", "text/csv", width="stretch")


def render_mapping() -> None:
    heading("SMART MAPPING", "Confirm how GridPilot understood your columns", "Do not rename your source file. Review the target field, confidence, and unit before analysis.")
    if st.session_state.raw_frame is None:
        md("<div class='empty'>Upload a CSV/XLSX file first, or use the Manual entry tab.</div>")
        return
    mapping = pd.DataFrame(st.session_state.mapping_rows)
    if mapping.empty:
        md("<div class='empty'>No source columns were detected.</div>")
        return
    options = ["Ignore", *svc.FIELD_CATALOG.keys()]
    edited = st.data_editor(mapping, column_config={"target": st.column_config.SelectboxColumn("GridPilot field", options=options, required=True), "confidence": st.column_config.NumberColumn("Confidence", format="%.2f")}, disabled=["source", "confidence", "reason"], hide_index=True, width="stretch", key="mapping_editor")
    st.caption("Low-confidence suggestions and duplicate targets are deliberately surfaced for human review. Applying a mapping creates a calculated in-session view; it does not edit the uploaded file.")
    a, b = st.columns(2)
    with a:
        if st.button("Apply mapping and validate", key="apply_mapping", type="primary", width="stretch"):
            apply_reviewed_mapping(edited); st.success("Mapping applied. Your workspace is ready for analysis."); st.rerun()
    with b:
        if st.button("Discard upload", key="discard_upload", width="stretch"):
            st.session_state.raw_frame = None; st.session_state.frame = None; st.session_state.source_mode = "demo"; st.session_state.mapping_rows = []; st.session_state.preview_quality = None; st.rerun()


def scenario_status(scenario: Any) -> tuple[bool, str]:
    if not isinstance(scenario, dict):
        return False, "Not run yet"
    if str(scenario.get("status", "")).strip().lower() == "completed":
        return True, "Completed using the existing engineering optimizer"
    return False, str(scenario.get("reason", "Scenario engine unavailable for this data."))


def scenario_for(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if st.session_state.source_mode == "demo":
        source_data = mp(data.get(kind))
        scenario = dict(rec(source_data, st.session_state.selected_property))
        # Battery and integrated processed summaries put completion on the root
        # document while the portfolio object contains the completed result.
        # Carry that explicit source status into the selected scenario so the
        # UI and exports do not contradict the stored engineering artifact.
        root_completed = str(source_data.get("status", "")).strip().lower() == "completed"
        has_result_sections = all(key in scenario for key in ("baseline", "optimized", "impact"))
        if not scenario.get("status") and root_completed and has_result_sections:
            scenario["status"] = "COMPLETED"
        return scenario
    return mp(st.session_state.get({"ev": "ev_scenario", "battery": "battery_scenario", "integrated": "integrated_scenario"}[kind]))


def scenario_button(kind: str, label: str, runner: Any) -> None:
    if st.session_state.source_mode == "demo":
        return
    if st.session_state.frame is None:
        note("Map or enter a dataset before running this scenario.", "warn")
        return
    if st.button(label, key=f"run_{kind}", type="primary"):
        with st.spinner("Running the existing engineering optimizer on this in-session dataset…"):
            result = runner(st.session_state.frame)
        st.session_state[{"ev": "ev_scenario", "battery": "battery_scenario", "integrated": "integrated_scenario"}[kind]] = result
        st.rerun()


def render_ev(data: dict[str, Any]) -> None:
    topbar("EV Optimizer", "Compare current charging behavior with a flexible charging scenario.")
    scenario = scenario_for("ev", data)
    complete, message = scenario_status(scenario)
    heading("EV WORKSPACE", "Make charging more solar-aware", "The optimizer preserves EV energy and evaluates a counterfactual schedule.")
    if st.session_state.source_mode != "demo":
        scenario_button("ev", "Run EV optimizer", svc.run_ev_scenario)
    if not complete:
        note(message, "warn")
        if st.session_state.source_mode != "demo":
            st.caption("Required mapped fields: Timestamp, Building Load, Solar Generation, EV Charging, and Tariff.")
        return
    baseline, optimized, impact = mp(scenario.get("baseline")), mp(scenario.get("optimized")), mp(scenario.get("impact"))
    sim_text = "Stored counterfactual scenario from the processed project outputs." if st.session_state.source_mode == "demo" else "Counterfactual scenario calculated from the reviewed upload using the existing EV optimizer."
    note(f"Optimization scenario — {sim_text} These are not guaranteed savings.", "sim")
    cards = [("BASELINE GRID ENERGY", fmt_energy(baseline.get("grid_energy_kWh")), "Historical current", "cyan"), ("SCENARIO GRID ENERGY", fmt_energy(optimized.get("grid_energy_kWh")), "Counterfactual", "violet"), ("GRID IMPACT", fmt_energy(impact.get("grid_reduction_kWh")), fmt_pct(impact.get("grid_reduction_pct")) + " vs current", "green"), ("COST IMPACT", fmt_inr(impact.get("cost_savings_INR")), fmt_pct(impact.get("cost_savings_pct")) + " vs current", "amber")]
    for column, item in zip(st.columns(4), cards):
        with column: metric(*item)
    a, b = st.columns(2)
    with a: st.plotly_chart(comparison_chart("Grid energy", "Grid energy", g(baseline, "grid_energy_kWh"), g(optimized, "grid_energy_kWh"), "kWh"), width="stretch")
    with b: st.plotly_chart(comparison_chart("Solar → EV allocation", "Solar → EV", g(baseline, "solar_to_EV_kWh"), g(optimized, "solar_to_EV_kWh"), "kWh"), width="stretch")
    with st.container(border=True):
        panel_title("Engineering checks")
        checks = [("EV energy conserved", scenario.get("validation", {}).get("energy_conserved")), ("Cost not increased", scenario.get("validation", {}).get("cost_not_increased")), ("Grid not increased", scenario.get("validation", {}).get("grid_not_increased"))]
        for label, ok in checks: md(f"<div class='check'><span>{esc(label)}</span><b class='{('pass' if ok else 'fail')}'>{'✓ Pass' if ok else '! Review'}</b></div>")


def render_battery(data: dict[str, Any]) -> None:
    topbar("Battery Intelligence", "Understand observed storage behavior and test a guarded dispatch scenario.")
    scenario = scenario_for("battery", data)
    complete, message = scenario_status(scenario)
    heading("STORAGE INTELLIGENCE", "Storage with guardrails", "Observed SOC is kept distinct from inferred effective capacity and scenario dispatch.")
    if st.session_state.source_mode != "demo":
        scenario_button("battery", "Run battery optimizer", svc.run_battery_scenario)
    if not complete:
        note(message, "warn")
        if st.session_state.source_mode != "demo": st.caption("Required mapped fields: Timestamp, Building Load, Solar Generation, Grid Import, Battery SOC, Charge, Discharge, and Tariff.")
        return
    baseline, optimized, impact, constraints = mp(scenario.get("baseline")), mp(scenario.get("optimized")), mp(scenario.get("impact")), mp(scenario.get("battery_constraints"))
    note("Optimization scenario — dispatch is counterfactual. Effective capacity is inferred from observed transitions and is not a manufacturer-rated specification.", "sim")
    summary = active_summary(data)
    observed_soc = mp(summary.get("averages")).get("battery_SOC_pct")
    st.markdown(battery_visual(observed_soc, "Historical calculated summary"), unsafe_allow_html=True)
    cards = [("OBSERVED AVERAGE SOC", fmt_pct(observed_soc), "Historical telemetry", "cyan"), ("INFERRED EFFECTIVE CAPACITY", fmt_energy(constraints.get("effective_capacity_kWh")), "Not a rated value", "violet"), ("GRID IMPACT", fmt_energy(impact.get("grid_reduction_kWh")), fmt_pct(impact.get("grid_reduction_pct")) + " vs current", "green"), ("COST IMPACT", fmt_inr(impact.get("cost_savings_INR")), fmt_pct(impact.get("cost_savings_pct")) + " vs current", "amber")]
    for column, item in zip(st.columns(4), cards):
        with column: metric(*item)
    a, b = st.columns(2)
    with a:
        soc = observed_soc
        fig = go.Figure(go.Bar(x=["Observed average SOC"], y=[n(soc)], marker_color=COLORS["cyan"])); fig.add_hline(y=n(constraints.get("SOC_min_pct")), line_dash="dash", line_color=COLORS["amber"], annotation_text="Observed minimum"); fig.add_hline(y=n(constraints.get("SOC_max_pct")), line_dash="dash", line_color=COLORS["green"], annotation_text="Observed maximum"); fig.update_layout(title="SOC summary and observed envelope", yaxis_title="SOC (%)", yaxis_range=[0, 100]); st.plotly_chart(figstyle(fig, 300), width="stretch")
    with b: st.plotly_chart(comparison_chart("Grid energy", "Grid energy", g(baseline, "grid_energy_kWh"), g(optimized, "grid_energy_kWh"), "kWh"), width="stretch")
    with st.container(border=True):
        panel_title("Operating constraints")
        rows = [("SOC envelope", f"{fmt_pct(constraints.get('SOC_min_pct'))} – {fmt_pct(constraints.get('SOC_max_pct'))}"), ("Charge limit", fmt_kw(constraints.get("max_charge_kW", constraints.get("charge_limit_kW")))), ("Discharge limit", fmt_kw(constraints.get("max_discharge_kW", constraints.get("discharge_limit_kW")))), ("Capacity basis", constraints.get("capacity_basis", "Inferred from observed transitions"))]
        for label, value in rows: md(f"<div class='check'><span>{esc(label)}</span><b>{esc(value)}</b></div>")


def render_optimization(data: dict[str, Any]) -> None:
    topbar("Optimization", "Evaluate coordinated solar, EV, battery and grid decisions without hiding negative results.")
    scenario = scenario_for("integrated", data)
    complete, message = scenario_status(scenario)
    heading("FLAGSHIP SCENARIO", "Current system vs optimized system", "The integrated engine preserves engineering validation and exposes trade-offs.")
    if st.session_state.source_mode != "demo": scenario_button("integrated", "Run integrated optimizer", svc.run_integrated_scenario)
    if not complete:
        note(message, "warn")
        if st.session_state.source_mode != "demo": st.caption("Required mapped fields: Timestamp, Building Load, Solar, EV, Tariff, Battery SOC, Charge, and Discharge.")
        return
    baseline, optimized, impact, validation = mp(scenario.get("baseline")), mp(scenario.get("optimized")), mp(scenario.get("impact")), mp(scenario.get("validation"))
    note("Current = historical baseline. Optimized = counterfactual scenario. A scenario estimate is not a measured result or a promise of savings.", "sim")
    grid_change = n(impact.get("grid_reduction_kWh")); cost_change = n(impact.get("cost_savings_INR"));
    if grid_change < 0 or cost_change < 0:
        note(f"Under this scenario, the system gets worse on at least one cost/energy measure: grid energy changes by {fmt_energy(grid_change)} and cost changes by {fmt_inr(cost_change)}. The result remains visible for technical credibility.", "error")
    cards = [("CURRENT GRID", fmt_energy(baseline.get("grid_energy_kWh")), "Historical baseline", "cyan"), ("SCENARIO GRID", fmt_energy(optimized.get("grid_energy_kWh")), "Counterfactual", "violet"), ("CURRENT COST", fmt_inr(baseline.get("cost_INR")), "Historical baseline", "amber"), ("SCENARIO COST", fmt_inr(optimized.get("cost_INR")), "Counterfactual", "violet"), ("PEAK GRID IMPACT", fmt_kw(impact.get("peak_grid_reduction_kW")), "Positive = lower peak", "green"), ("SOLAR → EV IMPACT", fmt_energy(impact.get("solar_to_EV_increase_kWh")), "Counterfactual allocation", "cyan"), ("BATTERY DISPATCH CHANGE", fmt_energy(impact.get("battery_discharge_change_kWh")), "Counterfactual", "violet"), ("VALID OPTIMIZATION DAYS", f"{n(mp(scenario.get('data_quality')).get('valid_optimization_days')):,.0f}", "Data-quality boundary", "green")]
    for row_start in range(0, len(cards), 4):
        for column, item in zip(st.columns(4), cards[row_start:row_start + 4]):
            with column: metric(*item)
    a, b, c = st.columns(3)
    with a: st.plotly_chart(comparison_chart("Grid energy", "Grid energy", g(baseline, "grid_energy_kWh"), g(optimized, "grid_energy_kWh"), "kWh"), width="stretch")
    with b: st.plotly_chart(comparison_chart("Cost", "Cost", g(baseline, "cost_INR"), g(optimized, "cost_INR"), "INR"), width="stretch")
    with c: st.plotly_chart(comparison_chart("Peak grid", "Peak grid", g(baseline, "peak_grid_kW"), g(optimized, "peak_grid_kW"), "kW"), width="stretch")
    with st.container(border=True):
        panel_title("Engineering validation")
        checks = [("EV energy conserved", validation.get("EV_energy_conserved")), ("SOC constraints valid", validation.get("SOC_constraints_valid")), ("No simultaneous charge / discharge", validation.get("no_simultaneous_charge_discharge")), ("Battery energy balance valid", validation.get("battery_energy_balance_valid")), ("Optimized grid non-negative", validation.get("optimized_grid_nonnegative"))]
        for label, ok in checks: md(f"<div class='check'><span>{esc(label)}</span><b class='{('pass' if ok else 'fail')}'>{'✓ Pass' if ok else '! Review'}</b></div>")


def render_whatif(data: dict[str, Any]) -> None:
    topbar("What-If", "Change assumptions and see a transparent planning estimate before committing to an engineering scenario.")
    summary = active_summary(data)
    integrated = scenario_for("integrated", data)
    ev = scenario_for("ev", data)
    battery = scenario_for("battery", data)
    i_complete, _ = scenario_status(integrated); e_complete, _ = scenario_status(ev); b_complete, _ = scenario_status(battery)
    heading("SCENARIO LAB", "Explore the levers that matter", "These controls scale available calculated impacts; they do not silently rerun the engineering engines.")
    note("Simulation estimate — not a measured result. Use Optimization when you need the full validated engine on a canonical dataset.", "sim")
    inferred_capacity = g(mp(battery.get("battery_constraints")), "effective_capacity_kWh") if b_complete else 0.0
    max_capacity = max(100.0, inferred_capacity * 2) if inferred_capacity else 500.0
    a, b, c, d = st.columns(4)
    with a: solar_change = st.slider("Solar capacity change", -20, 100, 0, 5, format="%d%%", key="whatif_solar")
    with b: ev_flex = st.slider("EV flexibility", 0, 60, 30, 5, format="%d%%", key="whatif_ev")
    with c: battery_capacity = st.slider("Battery capacity assumption", 0.0, float(max_capacity), float(inferred_capacity or max_capacity / 2), 5.0, format="%.0f kWh", key="whatif_battery_capacity")
    with d: peak_reduction = st.slider("Peak demand action", 0, 30, 0, 1, format="%d%%", key="whatif_peak")
    energy, kpi, demand = mp(summary.get("energy_kWh")), mp(summary.get("corrected_KPIs")), mp(summary.get("demand_kW"))
    baseline_grid = g(mp(integrated.get("baseline")), "grid_energy_kWh") if i_complete else g(energy, "grid_import")
    baseline_cost = g(mp(integrated.get("baseline")), "cost_INR") if i_complete else g(kpi, "estimated_grid_cost_INR")
    baseline_peak = g(mp(integrated.get("baseline")), "peak_grid_kW") if i_complete else g(demand, "peak_total_site_load")
    solar_effect = g(energy, "solar_generation") * max(0, solar_change) / 100.0 * 0.8
    ev_effect = g(mp(ev.get("impact")), "grid_reduction_kWh") * (ev_flex / 30.0) if e_complete else 0.0
    battery_effect = g(mp(battery.get("impact")), "grid_reduction_kWh") * (battery_capacity / inferred_capacity) if b_complete and inferred_capacity > 0 else 0.0
    scenario_grid = max(0.0, baseline_grid - solar_effect - ev_effect - battery_effect)
    tariff_change = st.slider("Tariff change assumption", -20, 30, 0, 5, format="%d%%", key="whatif_tariff")
    scenario_cost = max(0.0, baseline_cost * (1 + tariff_change / 100.0) * (scenario_grid / baseline_grid if baseline_grid else 1.0))
    scenario_peak = baseline_peak * (1 - peak_reduction / 100.0)
    cards = [("BASELINE GRID", fmt_energy(baseline_grid), "Starting point", "cyan"), ("SCENARIO GRID", fmt_energy(scenario_grid), "Planning estimate", "violet"), ("GRID CHANGE", fmt_energy(baseline_grid - scenario_grid), f"{((baseline_grid - scenario_grid) / baseline_grid * 100) if baseline_grid else 0:.1f}% estimate", "green"), ("SCENARIO COST", fmt_inr(scenario_cost), "Tariff-adjusted estimate", "amber")]
    for column, item in zip(st.columns(4), cards):
        with column: metric(*item)
    a, b = st.columns(2)
    with a: st.plotly_chart(comparison_chart("Grid energy estimate", "Grid energy", baseline_grid, scenario_grid, "kWh"), width="stretch")
    with b: st.plotly_chart(comparison_chart("Peak estimate", "Peak", baseline_peak, scenario_peak, "kW"), width="stretch")
    capacity_basis = "Battery capacity uses the effective capacity inferred from supplied records." if inferred_capacity else "Battery impact is unavailable until the existing battery scenario can infer effective capacity."
    basis = ["Solar lever uses calculated solar generation.", "EV lever is active only when the existing EV scenario has run.", capacity_basis, "Cost scales the current calculated cost by tariff and grid-energy assumptions."]
    with st.container(border=True):
        panel_title("Estimate basis")
        for item in basis: md(f"<div class='check'><span>{esc(item)}</span><b class='pass'>Traceable</b></div>")


def render_ai(data: dict[str, Any]) -> None:
    topbar("AI Insights", "Ask for an explanation of the calculated energy signals — not a replacement for engineering math.")
    summary = active_summary(data)
    heading("GROUNDED EXPLANATION", "Turn metrics into decisions", "GridPilot calculates first, then explains the result from the current workspace.")
    note("This explainer is grounded in the active calculated summary and stored scenario outputs. It does not invent telemetry or claim a live AI connection.")
    for insight in svc.insight_text(summary):
        md(f"<div class='insight'><b>{esc(insight['title'])}</b><p>{esc(insight['body'])}</p></div>")
    with st.container(border=True):
        panel_title("Ask GridPilot", "Try: Why is my grid dependency high? What happens if I increase solar? Why is cost changing?")
        with st.form("ask_gridpilot"):
            question = st.text_input("Question", placeholder="Why is my grid dependency high?")
            ask = st.form_submit_button("Explain from current data", type="primary")
        if ask and question.strip():
            answer = svc.answer_question(question, summary)
            st.session_state.qa_history.append({"question": question.strip(), "answer": answer})
        for item in reversed(st.session_state.qa_history[-6:]):
            md(f"<div class='check'><span><b>{esc(item['question'])}</b><br><span class='subtle'>{esc(item['answer'])}</span></span></div>")


def report_payload(data: dict[str, Any], report_type: str) -> dict[str, Any]:
    return {"title": f"GridPilot AI · {report_type}", "generated_at": datetime.now().isoformat(timespec="seconds"), "property": st.session_state.selected_property if st.session_state.source_mode == "demo" else "Uploaded workspace", "use_case": st.session_state.use_case, "source_mode": st.session_state.source_mode, "data_basis": source_descriptor()[1], "report_type": report_type, "summary": active_summary(data), "quality": active_quality(data), "ev_scenario": scenario_for("ev", data), "battery_scenario": scenario_for("battery", data), "integrated_scenario": scenario_for("integrated", data)}


def render_reports(data: dict[str, Any]) -> None:
    topbar("Reports", "Export the numbers, assumptions and validation context behind a decision.")
    heading("REPORT CENTER", "Build a decision-ready snapshot", "Downloads remain explicitly labelled as historical, calculated, or simulated.")
    report_type = st.selectbox("Report type", ["Executive report", "Energy report", "Optimization report", "Data quality report"], key="report_type")
    payload = report_payload(data, report_type)
    summary = payload["summary"]
    kpi = mp(summary.get("corrected_KPIs"))
    a, b, c, d = st.columns(4)
    for col, item in zip([a, b, c, d], [("SITE ENERGY", fmt_energy(mp(summary.get("energy_kWh")).get("total_site_load")), "Calculated", "cyan"), ("GRID DEPENDENCY", fmt_pct(kpi.get("operational_grid_dependency_pct")), "Calculated", "amber"), ("QUALITY", fmt_pct(payload["quality"].get("quality_score")), "Integrity indicator", "green"), ("SCENARIOS", "Included" if any(scenario_status(payload[key])[0] for key in ["ev_scenario", "battery_scenario", "integrated_scenario"]) else "Not run", "Counterfactuals only", "violet")]):
        with col: metric(*item)
    report_json = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    html_report = f"<html><head><meta charset='utf-8'><title>{esc(report_type)}</title></head><body><h1>{esc(payload['title'])}</h1><p>Generated {esc(payload['generated_at'])}</p><p>Data basis: {esc(payload['data_basis'])}</p><pre>{esc(report_json)}</pre></body></html>"
    a, b, c = st.columns(3)
    with a: st.download_button("Download JSON", report_json.encode("utf-8"), "gridpilot_report.json", "application/json", type="primary", width="stretch")
    with b: st.download_button("Download report HTML", html_report.encode("utf-8"), "gridpilot_report.html", "text/html", width="stretch")
    with c:
        if st.session_state.source_mode in {"uploaded", "manual"} and st.session_state.frame is not None:
            report_frame = st.session_state.frame
        else:
            report_frame = svc.demo_preview(st.session_state.selected_property, 1000)
        st.download_button("Download data CSV", report_frame.to_csv(index=False).encode("utf-8"), "gridpilot_report_data.csv", "text/csv", width="stretch")
    with st.expander("Preview report payload"):
        st.json(payload)
    note("PDF export is not enabled in this local Streamlit build. JSON, HTML and CSV exports preserve the same content without presenting a fake PDF button.")


def render_sidebar(data: dict[str, Any]) -> None:
    with st.sidebar:
        md("<div class='brand'><div class='bolt'>G</div><div><div class='brand-name'>GridPilot AI</div><div class='brand-sub'>Energy intelligence workspace</div></div></div>")
        md(source_badge())
        if st.session_state.source_mode == "demo":
            options = ["Portfolio", *names(data["energy"], data["ev"], data["battery"], data["integrated"])]
            current = st.session_state.selected_property if st.session_state.selected_property in options else "Portfolio"
            st.session_state.selected_property = st.selectbox("PROPERTY", options, index=options.index(current), key="sidebar_property")
        else:
            st.caption("Active property")
            st.write("Uploaded workspace")
        selected = st.radio("ENERGY WORKSPACE", NAV, index=NAV.index(st.session_state.current_page), key="workspace_nav")
        st.session_state.current_page = selected
        st.markdown("<div class='signed'><div class='signed-label'>Workspace owner</div><b>" + esc(st.session_state.user_name or "Energy operator") + "</b><div class='subtle'>" + esc(st.session_state.use_case) + "</div></div>", unsafe_allow_html=True)
        st.markdown("<div style='height:.7rem'></div>", unsafe_allow_html=True)
        if st.button("Add or replace data", width="stretch", key="sidebar_add_data"):
            set_page("Data Center"); st.rerun()
        if st.button("Return to start", width="stretch", key="sidebar_reset"):
            st.session_state.workspace_started = False; st.session_state.show_onboarding = False; st.rerun()
        st.caption("No live telemetry or production authentication is connected in this local build.")


def landing(data: dict[str, Any]) -> None:
    demo_summary = dict(rec(data["energy"], "Portfolio"))
    heading("GRIDPILOT AI · ENERGY INTELLIGENCE", "Understand your energy. Optimize your future.", "Turn energy data into clear insights, tested scenarios and actionable decisions.")
    left, right = st.columns([1.15, .85])
    with left:
        md(energy_scene_html(demo_summary, compact=True))
        a, b = st.columns(2)
        with a:
            if st.button("Start analysis", type="primary", width="stretch", key="landing_start"):
                st.session_state.show_onboarding = True; st.rerun()
        with b:
            if st.button("Try demo dataset", width="stretch", key="landing_demo"):
                set_demo(); st.rerun()
    with right:
        with st.container(border=True):
            panel_title("Start a workspace", "Local MVP — no password or OTP")
            md("<div class='step'><div class='step-no'>01</div><div><b>Bring data</b><span>CSV, XLSX or a guided table.</span></div></div><div class='step'><div class='step-no'>02</div><div><b>Review quality</b><span>Confirm mappings before analysis.</span></div></div><div class='step'><div class='step-no'>03</div><div><b>Test responsibly</b><span>History stays separate from scenarios.</span></div></div>")


def onboarding() -> None:
    heading("SET UP YOUR WORKSPACE", "What would you like to analyze?", "The choice changes the first guidance, not the data model.")
    name = st.text_input("Your name", value=st.session_state.user_name, placeholder="e.g. Prince")
    contact = st.text_input("Email or mobile number", value=st.session_state.user_contact, placeholder="name@example.com or +91…", help="Used only in this browser session to personalize this local MVP.")
    labels = ["Building", "Residential Society", "Industrial Facility", "EV Charging Site", "Solar + Storage", "Battery Energy Storage", "Complete Energy System"]
    use_case = st.selectbox("Primary use case", labels, index=labels.index(st.session_state.use_case) if st.session_state.use_case in labels else len(labels) - 1)
    a, b = st.columns(2)
    with a:
        if st.button("Continue to Energy Data Workspace", type="primary", width="stretch"):
            st.session_state.update(user_name=name.strip() or "Energy operator", user_contact=contact.strip(), use_case=use_case, workspace_started=True, show_onboarding=False, current_page="Data Center"); st.rerun()
    with b:
        if st.button("Explore the demo first", width="stretch"):
            st.session_state.update(user_name=name.strip() or "Energy operator", user_contact=contact.strip(), use_case=use_case); set_demo(); st.rerun()


def main() -> None:
    st.set_page_config(page_title="GridPilot AI", page_icon="G", layout="wide", initial_sidebar_state="expanded")
    init_state(); css()
    runtime = inspect_runtime()
    if runtime.permission_errors:
        st.error("GridPilot could not prepare its local folders. " + " ".join(runtime.permission_errors))
    elif runtime.invalid_files:
        st.error("GridPilot found a processed file it cannot read. Re-run the data pipeline or upload a fresh dataset in Data Center.")
    elif runtime.missing_demo_files:
        st.info("Demo data is not available locally yet. You can still open the app: upload a CSV/XLSX file or use the guided manual table in Data Center.")
    data = source()
    if not st.session_state.workspace_started:
        if st.session_state.show_onboarding: onboarding()
        else: landing(data)
        return
    if not data.get("energy") and st.session_state.source_mode == "demo":
        st.warning("The bundled demo dataset is not available locally yet. Open Data Center to upload a file or enter a guided table; no fake values will be shown.")
        if st.button("Open Data Center", type="primary", key="missing_demo_data_center"):
            set_page("Data Center"); st.rerun()
        return
    render_sidebar(data)
    page = st.session_state.current_page
    if page == "Overview": render_overview(data)
    elif page == "Data Center": render_data_upload(data)
    elif page == "Analytics": render_analytics(data)
    elif page == "Energy Flow": render_energy_flow(data)
    elif page == "EV Optimizer": render_ev(data)
    elif page == "Battery Intelligence": render_battery(data)
    elif page == "Optimization": render_optimization(data)
    elif page == "What-If": render_whatif(data)
    elif page == "AI Insights": render_ai(data)
    elif page == "Reports": render_reports(data)


if __name__ == "__main__":
    main()

