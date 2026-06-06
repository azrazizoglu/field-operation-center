import streamlit as st
import gspread
import pandas as pd
import folium
from streamlit_folium import st_folium
from google_auth_oauthlib.flow import InstalledAppFlow
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderUnavailable, GeocoderServiceError
import math
import re
import csv
import json
import time
import requests
from datetime import date, datetime
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp
import os
from dotenv import load_dotenv

try:
    import plotly.express as px
    import plotly.graph_objects as go
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

# ─────────────────────────────────────────────
# 1. SYSTEM SETTINGS
# ─────────────────────────────────────────────
load_dotenv()

# Uygulama dizini — TASINABILIR yollar icin (yerel + Streamlit Cloud ayni calisir).
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# gspread anahtari yalnizca USE_LOCAL_CSV=False (Google Sheets) modunda kullanilir;
# yerel-CSV varsayilaninda erisilmez. Mutlak/kisisel yol gomulmesin diye env tabanli.
KEY_PATH         = os.getenv("MVRP_KEY_PATH", os.path.join(BASE_DIR, "key.json"))
SPREADSHEET_NAME = os.getenv("SPREADSHEET_NAME")
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# ── VERI KAYNAGI ──────────────────────────────────────────────────────────────
# Uygulama Google Sheets'i (gspread) veritabani olarak kullanabilir; ANCAK
# interaktif OAuth (run_local_server) bazi ortamlarda calismaz ve demo/gelistirme
# icin gereksiz surtunme yaratir. USE_LOCAL_CSV=True iken, gspread worksheet
# arayuzunu taklit eden yerel-CSV destekli bir katman kullanilir: uygulama OAuth
# olmadan calisir, veriyi LOCAL_CSV_PATH'ten OKUR ve oraya YAZAR. Boylece "tum
# node'lar basta mavi -> ziyaret -> status guncelle -> DB guncelle -> yeniden
# rota" dongusu Google baglantisi olmadan da uctan uca calisir.
USE_LOCAL_CSV  = os.getenv("MVRP_LOCAL_CSV", "1") == "1"
# Varsayilan: mvrp.py ile AYNI dizindeki CSV (mutlak Windows yolu yerine) ->
# hem yerelde hem Streamlit Cloud'da calisir.
LOCAL_CSV_PATH = os.getenv(
    "MVRP_CSV_PATH", os.path.join(BASE_DIR, "cankaya_60_dataset.csv")
)
# ── KALICI SAHA DURUMU ────────────────────────────────────────────────────────
# st.session_state yalnizca bellektedir; sayfa yenileme / baglanti kopmasi /
# sunucu yeniden baslatma ekibi, depolari, randevulari ve hesaplanan rotalari
# silerdi (saha icin kritik kayip). Asagidaki save/load katmani bu durumu CSV'nin
# yanindaki bir JSON dosyasina yazar ve acilista geri yukler. MVRP_STATE_PATH ile
# ezilebilir (testler her calistirmada izole/temiz bir dosya kullanir).
STATE_PATH = os.getenv(
    "MVRP_STATE_PATH",
    os.path.join(os.path.dirname(LOCAL_CSV_PATH) or ".", "field_state.json"),
)

st.set_page_config(page_title="Field Operations Center", page_icon="🎯", layout="wide")

# ── PROFESYONEL TEMA: marka kimligi (CSS + baslik bari). UI cilasi;
#    islevsellik degismez. Tema 'Logistics Command' (Navy/Amber).
st.markdown("""<style>
/* =========================================================================
   ATLAS OPERATIONS — Field Operations Center
   Premium enterprise design system · Streamlit 1.55 · light · WCAG-AA
   Spine: Stripe Dashboard · restraint: Linear · KPI rail: Geist
   Safe selectors only (data-testid / data-baseweb / aria-label / tags).
   ========================================================================= */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;440;500;600;650;700&display=swap');

/* ---------------------------------- Tokens -------------------------------- */
:root{
  --font:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
  --mono:'SFMono-Regular',ui-monospace,Consolas,'Liberation Mono',Menlo,monospace;

  /* accent (indigo) */
  --c-primary:#635BFF; --c-primary-600:#5249E6; --c-primary-700:#443BC4;
  --c-primary-soft:#EEEDFF; --c-primary-ring:rgba(99,91,255,.32); --c-accent:#7A73FF;

  /* semantic */
  --c-success:#1F9254; --c-success-bg:#E7F4EC; --c-success-bd:#BFE3CC; --c-success-ink:#176B3E;
  --c-warning:#B25E09; --c-warning-bg:#FBF0E1; --c-warning-bd:#F0D5AE; --c-warning-ink:#8A4806;
  --c-danger:#CD3D64;  --c-danger-bg:#FBE9EF;  --c-danger-bd:#F2C2D1;  --c-danger-ink:#A52647;

  /* cool slate neutral ramp */
  --n50:#F6F8FB; --n100:#EFF2F7; --n200:#E6E9EF; --n300:#D5DAE3; --n400:#A7B0C0;
  --n500:#6B7280; --n600:#4B5468; --n700:#353A4D; --n800:#252A3D; --n900:#1A1F36;

  --bg:#F6F8FB; --surface:#FFFFFF; --surface-2:#FBFCFE;
  --bd:#E6E9EF; --bd-strong:#D5DAE3;
  --text:#1A1F36; --text-muted:#6B7280; --text-faint:#8A93A6;

  /* radii */
  --r-sm:8px; --r-md:12px; --r-lg:16px; --r-xl:20px; --r-pill:999px;

  /* elevation — layered translucent (Stripe) */
  --sh-xs:0 1px 2px rgba(26,31,54,.06);
  --sh-sm:0 1px 3px rgba(26,31,54,.07), 0 1px 2px rgba(26,31,54,.04);
  --sh-md:0 4px 12px rgba(26,31,54,.08), 0 2px 4px rgba(26,31,54,.04);
  --sh-lg:0 12px 32px rgba(26,31,54,.10), 0 4px 10px rgba(26,31,54,.05);
  --sh-primary:0 6px 16px rgba(99,91,255,.30);

  --ease:cubic-bezier(.4,0,.2,1);
  --dur:170ms;
  --sp:8px;
}

/* ----------------------------- Canvas & base ----------------------------- */
html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"]{
  font-family:var(--font); color:var(--text);
  background:
    radial-gradient(1200px 540px at 88% -8%, rgba(99,91,255,.06), transparent 60%),
    radial-gradient(900px 480px at -6% 4%, rgba(122,115,255,.05), transparent 55%),
    var(--bg);
  -webkit-font-smoothing:antialiased; -moz-osx-font-smoothing:grayscale;
  text-rendering:optimizeLegibility;
}
[data-testid="stAppViewContainer"]{ background:transparent; }
[data-testid="stMain"]{ background:transparent; }
[data-testid="stMain"] .block-container{
  padding:1.6rem 2.25rem 4rem !important; max-width:1400px;
}

/* ----------------------------- Hide chrome ------------------------------- */
[data-testid="stToolbar"]{ display:none !important; }
[data-testid="stDecoration"]{ display:none !important; }
[data-testid="stStatusWidget"]{ display:none !important; }
#MainMenu{ display:none !important; }
footer{ display:none !important; }
[data-testid="stHeader"]{
  height:0 !important; min-height:0 !important;
  background:transparent !important; box-shadow:none !important; border:none !important;
}

/* ------------------------------ Typography ------------------------------- */
[data-testid="stMain"] h1{
  font-size:30px; font-weight:700; letter-spacing:-.022em; line-height:1.18;
  color:var(--text); margin:.1rem 0 .3rem;
}
[data-testid="stMain"] h2{
  font-size:22px; font-weight:650; letter-spacing:-.012em; color:var(--text);
  margin:1.6rem 0 .6rem; padding-bottom:.55rem; border-bottom:1px solid var(--bd);
}
[data-testid="stMain"] h3{
  font-size:18px; font-weight:600; letter-spacing:-.006em; color:var(--text);
  margin:1.1rem 0 .5rem;
}
[data-testid="stMain"] h4{
  font-size:14.5px; font-weight:650; letter-spacing:.002em; color:var(--n700);
  margin:.9rem 0 .4rem;
}
[data-testid="stMain"] p,
[data-testid="stMain"] li,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p{
  font-size:14px; line-height:1.55; color:#3B4252;
}
[data-testid="stMain"] strong{ color:var(--text); font-weight:600; }
[data-testid="stMain"] a{ color:var(--c-primary-600); text-decoration:none; font-weight:500; }
[data-testid="stMain"] a:hover{ color:var(--c-primary-700); text-decoration:underline; text-underline-offset:2px; }
[data-testid="stMain"] code{
  font-family:var(--mono); background:var(--c-primary-soft); color:var(--c-primary-700);
  padding:.10em .42em; border-radius:6px; font-size:.86em; font-weight:500;
}
[data-testid="stMain"] blockquote{
  border-left:3px solid var(--c-primary); background:var(--c-primary-soft);
  margin:.6rem 0; padding:.65rem .95rem; border-radius:0 var(--r-sm) var(--r-sm) 0;
  color:var(--n700); font-size:13.5px;
}
[data-testid="stMain"] blockquote p{ margin:0; }

/* ------------------------------- Sidebar --------------------------------- */
[data-testid="stSidebar"]{
  background:linear-gradient(180deg,#FFFFFF 0%, #FBFCFE 100%) !important;
  border-right:1px solid var(--bd);
  box-shadow:1px 0 0 rgba(26,31,54,.02);
}
[data-testid="stSidebar"] > div{ background:transparent !important; }
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{ padding-top:1.3rem; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1{
  font-size:16px; font-weight:700; letter-spacing:-.01em; color:var(--text);
  display:flex; align-items:center; gap:.4rem; margin-bottom:.3rem;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3{
  font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase;
  color:var(--text-faint); margin:1.3rem 0 .4rem; padding-top:.9rem;
  border-top:1px solid var(--bd); border-bottom:none;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label p{ font-size:13px; color:var(--n600); }
[data-testid="stSidebar"] hr{
  margin:.85rem 0; border:none; height:1px;
  background:linear-gradient(90deg, transparent, var(--bd), transparent);
}

/* ----------------------------- KPI metric cards -------------------------- */
[data-testid="stMetric"]{
  background:var(--surface);
  border:1px solid var(--bd);
  border-radius:var(--r-md);
  padding:18px 20px 16px;
  box-shadow:var(--sh-sm);
  position:relative; overflow:hidden;
  transition:box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease), border-color var(--dur) var(--ease);
}
/* Geist-style accent rail: indigo, wipes in on hover */
[data-testid="stMetric"]::before{
  content:""; position:absolute; left:0; top:0; bottom:0; width:3px;
  background:linear-gradient(180deg,var(--c-primary),var(--c-accent));
  transform:scaleY(.35); transform-origin:top; opacity:.55;
  transition:transform var(--dur) var(--ease), opacity var(--dur) var(--ease);
}
[data-testid="stMetric"]:hover{
  box-shadow:var(--sh-md); transform:translateY(-2px); border-color:var(--bd-strong);
}
[data-testid="stMetric"]:hover::before{ transform:scaleY(1); opacity:1; }
[data-testid="stMetricLabel"]{
  font-size:12px !important; font-weight:600; letter-spacing:.04em;
  text-transform:uppercase; color:var(--text-muted) !important;
}
[data-testid="stMetricLabel"] p{ font-size:12px !important; color:var(--text-muted) !important; }
[data-testid="stMetricValue"]{
  font-size:30px !important; font-weight:700; letter-spacing:-.02em;
  color:var(--text) !important; line-height:1.15; margin-top:2px;
  font-variant-numeric:tabular-nums; font-feature-settings:"tnum" 1;
}
[data-testid="stMetricDelta"]{ font-size:13px !important; font-weight:600; }
[data-testid="stMetricDelta"] svg{ width:.9rem; height:.9rem; }

/* --------------------------------- Tabs ---------------------------------- */
[data-baseweb="tab-list"]{
  gap:4px; background:var(--surface);
  border:1px solid var(--bd); border-radius:var(--r-md);
  padding:5px; box-shadow:var(--sh-xs); margin-bottom:1.1rem;
}
[data-baseweb="tab-list"] button[role="tab"]{
  background:transparent !important; border:none !important; border-radius:var(--r-sm) !important;
  padding:8px 16px !important; height:auto !important;
  font-size:13.5px !important; font-weight:550 !important; color:var(--text-muted) !important;
  transition:background var(--dur) var(--ease), color var(--dur) var(--ease);
}
[data-baseweb="tab-list"] button[role="tab"]:hover{
  background:var(--c-primary-soft) !important; color:var(--c-primary-700) !important;
}
[data-baseweb="tab-list"] button[role="tab"][aria-selected="true"]{
  background:linear-gradient(180deg,#FFFFFF,#FBFAFF) !important;
  color:var(--c-primary-700) !important; font-weight:650 !important;
  box-shadow:var(--sh-sm); border:1px solid var(--bd) !important;
}
[data-baseweb="tab-list"] button[role="tab"] [data-testid="stMarkdownContainer"] p{
  font-size:13.5px !important; font-weight:inherit !important; color:inherit !important;
}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"]{ display:none !important; }
[data-baseweb="tab-panel"]{ padding-top:.4rem; }

/* ------------------------------- Buttons --------------------------------- */
[data-testid="stButton"] > button,
[data-testid="stDownloadButton"] > button{
  font-family:var(--font); font-size:13.5px; font-weight:600; letter-spacing:.002em;
  border-radius:var(--r-sm); padding:.5rem 1rem; min-height:38px;
  border:1px solid var(--bd-strong); background:var(--surface); color:var(--n700);
  box-shadow:var(--sh-xs);
  transition:background var(--dur) var(--ease), border-color var(--dur) var(--ease),
             color var(--dur) var(--ease), box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
}
[data-testid="stButton"] > button:hover,
[data-testid="stDownloadButton"] > button:hover{
  background:#FFFFFF; border-color:#C2C9D6; color:var(--text);
  box-shadow:var(--sh-sm); transform:translateY(-1px);
}
[data-testid="stButton"] > button:active,
[data-testid="stDownloadButton"] > button:active{ transform:translateY(0); box-shadow:var(--sh-xs); }
[data-testid="stButton"] > button:focus-visible,
[data-testid="stDownloadButton"] > button:focus-visible{
  outline:none; box-shadow:0 0 0 3px var(--c-primary-ring);
}

/* Primary (e.g. 🚀 CALCULATE ASSIGNMENTS) */
[data-testid="stButton"] > button[kind="primary"],
[data-testid="stDownloadButton"] > button[kind="primary"]{
  background:linear-gradient(180deg,var(--c-primary),var(--c-primary-600));
  border:1px solid var(--c-primary-600); color:#FFFFFF;
  box-shadow:var(--sh-primary);
}
[data-testid="stButton"] > button[kind="primary"]:hover,
[data-testid="stDownloadButton"] > button[kind="primary"]:hover{
  background:linear-gradient(180deg,var(--c-primary-600),var(--c-primary-700));
  box-shadow:0 8px 20px rgba(99,91,255,.38); transform:translateY(-1px);
}
[data-testid="stButton"] > button[kind="primary"]:active{ transform:translateY(0); }
[data-testid="stButton"] > button[kind="primary"]:focus-visible{
  outline:none; box-shadow:0 0 0 3px var(--c-primary-ring), var(--sh-primary);
}
[data-testid="stButton"] > button[kind="primary"] p{ color:#FFFFFF !important; }

/* --------- Semantic action buttons (aria-label mirrors visible label) ----- */
/* ✅ SIGNED -> green : soft chip at rest, fills on hover */
[data-testid="stButton"] > button[aria-label*="SIGNED"]{
  background:var(--c-success-bg); border-color:var(--c-success-bd); color:var(--c-success-ink);
}
[data-testid="stButton"] > button[aria-label*="SIGNED"] p{ color:var(--c-success-ink) !important; font-weight:600 !important; }
[data-testid="stButton"] > button[aria-label*="SIGNED"]:hover{
  background:var(--c-success); border-color:var(--c-success); color:#FFFFFF;
  box-shadow:0 6px 16px rgba(31,146,84,.28); transform:translateY(-1px);
}
[data-testid="stButton"] > button[aria-label*="SIGNED"]:hover p{ color:#FFFFFF !important; }
[data-testid="stButton"] > button[aria-label*="SIGNED"]:focus-visible{
  outline:none; box-shadow:0 0 0 3px rgba(31,146,84,.26);
}
/* 🔥 WARM -> amber */
[data-testid="stButton"] > button[aria-label*="WARM"]{
  background:var(--c-warning-bg); border-color:var(--c-warning-bd); color:var(--c-warning-ink);
}
[data-testid="stButton"] > button[aria-label*="WARM"] p{ color:var(--c-warning-ink) !important; font-weight:600 !important; }
[data-testid="stButton"] > button[aria-label*="WARM"]:hover{
  background:var(--c-warning); border-color:var(--c-warning); color:#FFFFFF;
  box-shadow:0 6px 16px rgba(178,94,9,.26); transform:translateY(-1px);
}
[data-testid="stButton"] > button[aria-label*="WARM"]:hover p{ color:#FFFFFF !important; }
[data-testid="stButton"] > button[aria-label*="WARM"]:focus-visible{
  outline:none; box-shadow:0 0 0 3px rgba(178,94,9,.26);
}
/* ❌ REJECTED -> red */
[data-testid="stButton"] > button[aria-label*="REJECTED"]{
  background:var(--c-danger-bg); border-color:var(--c-danger-bd); color:var(--c-danger-ink);
}
[data-testid="stButton"] > button[aria-label*="REJECTED"] p{ color:var(--c-danger-ink) !important; font-weight:600 !important; }
[data-testid="stButton"] > button[aria-label*="REJECTED"]:hover{
  background:var(--c-danger); border-color:var(--c-danger); color:#FFFFFF;
  box-shadow:0 6px 16px rgba(205,61,100,.28); transform:translateY(-1px);
}
[data-testid="stButton"] > button[aria-label*="REJECTED"]:hover p{ color:#FFFFFF !important; }
[data-testid="stButton"] > button[aria-label*="REJECTED"]:focus-visible{
  outline:none; box-shadow:0 0 0 3px rgba(205,61,100,.28);
}

/* -------------------------- Inputs / number / select --------------------- */
[data-testid="stTextInput"] label,
[data-testid="stNumberInput"] label,
[data-testid="stSelectbox"] label,
[data-testid="stDateInput"] label,
[data-testid="stTimeInput"] label,
[data-testid="stTextArea"] label,
label[data-testid="stWidgetLabel"]{
  font-size:12.5px !important; font-weight:600 !important; color:var(--n600) !important;
  letter-spacing:.005em; margin-bottom:.3rem;
}
[data-testid="stTextInput"] label p,
[data-testid="stNumberInput"] label p{ font-size:12.5px !important; font-weight:600 !important; color:var(--n600) !important; }

[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input,
[data-testid="stTimeInput"] input,
[data-testid="stTextArea"] textarea{
  font-family:var(--font); font-size:14px; color:var(--text) !important;
  background:var(--surface) !important;
  border:1px solid var(--bd-strong) !important; border-radius:var(--r-sm) !important;
  padding:.55rem .7rem; min-height:38px; box-shadow:var(--sh-xs);
  transition:border-color .15s var(--ease), box-shadow .15s var(--ease), background .15s var(--ease);
}
[data-testid="stTextInput"] input::placeholder,
[data-testid="stNumberInput"] input::placeholder{ color:var(--text-faint); }
[data-testid="stTextInput"] input:hover,
[data-testid="stNumberInput"] input:hover{ border-color:#C2C9D6 !important; }
[data-testid="stTextInput"] input:focus,
[data-testid="stNumberInput"] input:focus,
[data-testid="stDateInput"] input:focus,
[data-testid="stTimeInput"] input:focus,
[data-testid="stTextArea"] textarea:focus{
  outline:none !important; border-color:var(--c-primary) !important;
  box-shadow:0 0 0 3px var(--c-primary-ring) !important; background:#FFFFFF !important;
}
/* baseweb input wrappers — strip double border, mirror focus ring */
[data-testid="stTextInput"] div[data-baseweb="input"],
[data-testid="stNumberInput"] div[data-baseweb="input"],
[data-testid="stNumberInput"] div[data-baseweb="base-input"]{
  background:transparent !important; border:none !important; box-shadow:none !important; border-radius:var(--r-sm) !important;
}
[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within,
[data-testid="stNumberInput"] div[data-baseweb="input"]:focus-within{
  border-color:var(--c-primary) !important; box-shadow:0 0 0 3px var(--c-primary-ring) !important;
}
/* number stepper */
[data-testid="stNumberInput"] button{
  background:var(--surface-2) !important; border-left:1px solid var(--bd) !important;
  color:var(--text-muted) !important; transition:background .15s var(--ease), color .15s var(--ease);
}
[data-testid="stNumberInput"] button:hover{ background:var(--c-primary-soft) !important; color:var(--c-primary-700) !important; }

/* select (baseweb) */
[data-baseweb="select"] > div{
  background:var(--surface) !important; border:1px solid var(--bd-strong) !important;
  border-radius:var(--r-sm) !important; min-height:38px; font-size:14px; box-shadow:var(--sh-xs);
  transition:border-color .15s var(--ease), box-shadow .15s var(--ease);
}
[data-baseweb="select"] > div:hover{ border-color:#C2C9D6 !important; }
[data-baseweb="select"]:focus-within > div{
  border-color:var(--c-primary) !important; box-shadow:0 0 0 3px var(--c-primary-ring) !important;
}
[data-baseweb="popover"] [role="listbox"]{
  background:var(--surface) !important; border:1px solid var(--bd) !important;
  border-radius:var(--r-md) !important; box-shadow:var(--sh-lg) !important; padding:.25rem; overflow:hidden;
}
[data-baseweb="popover"] [role="option"]{
  border-radius:6px !important; font-size:14px !important; color:var(--text) !important;
}
[data-baseweb="popover"] [role="option"]:hover{ background:var(--c-primary-soft) !important; }
[data-baseweb="popover"] [aria-selected="true"]{ background:var(--c-primary-soft) !important; color:var(--c-primary-700) !important; }
[data-baseweb="tag"]{
  background:var(--c-primary-soft) !important; color:var(--c-primary-700) !important;
  border-radius:6px !important; font-size:.78rem !important; font-weight:550 !important;
  border:1px solid rgba(99,91,255,.22) !important;
}

/* slider */
[data-testid="stSlider"] [data-baseweb="slider"] div[role="slider"]{
  background:var(--c-primary) !important; border:2px solid #FFFFFF !important; box-shadow:var(--sh-sm);
}

/* ----------------------- Map: framed elevated card ----------------------- */
[data-testid="stIFrame"]{
  border-radius:var(--r-lg) !important;
  border:1px solid var(--bd-strong) !important;
  box-shadow:var(--sh-lg) !important;
  overflow:hidden !important; background:var(--surface);
}
[data-testid="stIFrame"] iframe,
iframe[title="streamlit_folium.st_folium"],
iframe[title="st.iframe"]{
  border-radius:var(--r-lg) !important; display:block;
}
.element-container:has(> [data-testid="stIFrame"]),
[data-testid="stElementContainer"]:has(> [data-testid="stIFrame"]){ border-radius:var(--r-lg); }

/* -------------------------------- Alerts --------------------------------- */
[data-testid="stAlert"]{
  border-radius:var(--r-md); border:1px solid var(--bd);
  box-shadow:var(--sh-xs); padding:.85rem 1rem; font-size:13.5px;
  background:var(--surface);
}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] p{ font-size:13.5px; }
/* semantic tints via :has() on alert-content testids */
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]){ background:var(--c-primary-soft); border-color:#D9D7FF; }
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]){ background:var(--c-success-bg); border-color:var(--c-success-bd); }
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]){ background:var(--c-warning-bg); border-color:var(--c-warning-bd); }
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]){ background:var(--c-danger-bg); border-color:var(--c-danger-bd); }

/* ------------------------------- Expanders ------------------------------- */
[data-testid="stExpander"]{
  border:1px solid var(--bd) !important; border-radius:var(--r-md) !important;
  background:var(--surface); box-shadow:var(--sh-xs); overflow:hidden; margin-bottom:.6rem;
  transition:box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);
}
[data-testid="stExpander"]:hover{ box-shadow:var(--sh-sm); border-color:var(--bd-strong); }
[data-testid="stExpander"] summary,
[data-testid="stExpander"] details > summary{
  font-size:14px !important; font-weight:600 !important; color:var(--text) !important;
  padding:.75rem 1rem !important; background:var(--surface-2);
  transition:background .15s var(--ease), color .15s var(--ease);
}
[data-testid="stExpander"] summary:hover{ background:var(--c-primary-soft); color:var(--c-primary-700) !important; }
[data-testid="stExpander"] [data-testid="stExpanderDetails"]{ padding:.5rem 1rem 1rem; }

/* ---------------------------- DataFrame / tables ------------------------- */
[data-testid="stDataFrame"]{
  border:1px solid var(--bd) !important; border-radius:var(--r-md) !important;
  box-shadow:var(--sh-sm); overflow:hidden; background:var(--surface);
}
[data-testid="stDataFrame"] [role="columnheader"]{
  background:var(--surface-2) !important; color:var(--n600) !important;
  font-weight:650 !important; font-size:12.5px !important; letter-spacing:.01em;
  border-bottom:1px solid var(--bd) !important;
}
[data-testid="stDataFrame"] [role="gridcell"]{
  font-size:13px !important; color:var(--n800) !important; font-variant-numeric:tabular-nums;
}
[data-testid="stTable"] table{
  border-collapse:separate; border-spacing:0; font-size:13px;
  border:1px solid var(--bd); border-radius:var(--r-md); overflow:hidden;
}
[data-testid="stTable"] thead th{
  background:var(--surface-2); font-weight:650; color:var(--n600);
  font-size:12.5px; padding:.6rem .8rem; border-bottom:1px solid var(--bd);
}
[data-testid="stTable"] tbody td{ padding:.55rem .8rem; border-bottom:1px solid var(--n100); }
[data-testid="stTable"] tbody tr:hover td{ background:#FAFBFE; }

/* ------------------------------- Dividers -------------------------------- */
[data-testid="stMain"] hr, hr{
  border:none; height:1px; margin:1.4rem 0;
  background:linear-gradient(90deg, transparent, var(--bd) 18%, var(--bd) 82%, transparent);
}

/* ----------------------- Captions / progress / spinner ------------------- */
[data-testid="stCaptionContainer"], small{ color:var(--text-faint) !important; font-size:12px; }
[data-testid="stProgress"] div[role="progressbar"] > div{
  background:linear-gradient(90deg,var(--c-primary),var(--c-accent)) !important; border-radius:var(--r-pill);
}
[data-testid="stSpinner"] svg{ color:var(--c-primary) !important; }
[data-testid="stSpinner"] i{ border-top-color:var(--c-primary) !important; }

/* ------------------------------- Scrollbar ------------------------------- */
*::-webkit-scrollbar{ width:11px; height:11px; }
*::-webkit-scrollbar-track{ background:transparent; }
*::-webkit-scrollbar-thumb{
  background:#CDD3DE; border-radius:var(--r-pill);
  border:3px solid var(--bg); background-clip:padding-box;
}
*::-webkit-scrollbar-thumb:hover{ background:#AEB6C6; background-clip:padding-box; border:3px solid var(--bg); }
[data-testid="stSidebar"] ::-webkit-scrollbar-thumb{ border-color:var(--surface); }
::selection{ background:rgba(99,91,255,.18); color:var(--c-primary-700); }
:focus-visible{ outline:2px solid var(--c-primary-ring); outline-offset:1px; }

/* --------------------- Premium header app-bar (header_html) --------------- */
.foc-appbar{
  display:flex; align-items:center; gap:14px;
  padding:16px 20px; margin:0 0 22px 0;
  background:linear-gradient(180deg,#FFFFFF,#FBFCFE);
  border:1px solid var(--bd); border-radius:var(--r-lg);
  box-shadow:var(--sh-md); position:relative; overflow:hidden;
}
.foc-appbar::after{
  content:""; position:absolute; inset:0;
  background:radial-gradient(420px 120px at 92% -40%, rgba(99,91,255,.10), transparent 70%);
  pointer-events:none;
}
.foc-appbar .foc-logo{
  width:42px; height:42px; flex:0 0 42px; border-radius:11px;
  background:linear-gradient(140deg,var(--c-accent),var(--c-primary));
  display:flex; align-items:center; justify-content:center; box-shadow:var(--sh-primary);
}
.foc-appbar .foc-titles{ display:flex; flex-direction:column; line-height:1.2; z-index:1; }
.foc-appbar .foc-title{ font-family:var(--font); font-size:19px; font-weight:700; letter-spacing:-.02em; color:var(--text); }
.foc-appbar .foc-tag{ font-family:var(--font); font-size:12.5px; font-weight:500; color:var(--text-muted); letter-spacing:.005em; margin-top:1px; }
.foc-appbar .foc-badge{
  margin-left:auto; z-index:1; display:inline-flex; align-items:center; gap:6px;
  font-family:var(--font); font-size:11.5px; font-weight:600; letter-spacing:.03em;
  color:var(--c-success); background:var(--c-success-bg);
  border:1px solid var(--c-success-bd); border-radius:var(--r-pill); padding:5px 11px;
}
.foc-appbar .foc-dot{ width:7px; height:7px; border-radius:50%; background:var(--c-success); box-shadow:0 0 0 3px rgba(31,146,84,.18); }/* ===== CRITIQUE-PANEL REFINEMENTS (premium pass 2) ===== */
/* buttons — high */
/* PYTHON (mvrp.py): add help= to each disposition button so Streamlit emits a title attr the CSS can hook:
   line 1892: st.button("✅ SIGNED",   help="SIGNED",   use_container_width=True, type="secondary")
   line 1911: cb1.button("🔥 WARM",     help="WARM",     use_container_width=True)
   line 1927: cb2.button("❌ REJECTED", help="REJECTED", use_container_width=True)
   Then REPLACE the dead aria-label rules with title-based selectors (aria-label kept as fallback): */
[data-testid="stButton"] > button[title*="SIGNED"],[data-testid="stButton"] > button[aria-label*="SIGNED"]{background:var(--c-success-bg) !important;border-color:var(--c-success-bd) !important;}
[data-testid="stButton"] > button[title*="SIGNED"] p,[data-testid="stButton"] > button[aria-label*="SIGNED"] p{color:var(--c-success-ink) !important;font-weight:600 !important;}
[data-testid="stButton"] > button[title*="WARM"],[data-testid="stButton"] > button[aria-label*="WARM"]{background:var(--c-warning-bg) !important;border-color:var(--c-warning-bd) !important;}
[data-testid="stButton"] > button[title*="WARM"] p,[data-testid="stButton"] > button[aria-label*="WARM"] p{color:var(--c-warning-ink) !important;font-weight:600 !important;}
[data-testid="stButton"] > button[title*="REJECTED"],[data-testid="stButton"] > button[aria-label*="REJECTED"]{background:var(--c-danger-bg) !important;border-color:var(--c-danger-bd) !important;}
[data-testid="stButton"] > button[title*="REJECTED"] p,[data-testid="stButton"] > button[aria-label*="REJECTED"] p{color:var(--c-danger-ink) !important;font-weight:600 !important;}
/* operations panel — high */
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] h3):has([data-testid="stTextInput"]):has([data-testid="stButton"]){background:linear-gradient(180deg,#FFFFFF,#FBFCFE);border:1px solid #E6E9EF;border-radius:var(--r-lg);box-shadow:0 1px 3px rgba(26,31,54,.06),0 8px 24px rgba(26,31,54,.07);padding:18px 18px 20px;}
/* operations panel — high */
[data-testid="stVerticalBlock"]:has([data-testid="stTimeInput"]):has([data-testid="stButton"]){background:var(--surface-2);border:1px solid var(--bd) !important;border-radius:var(--r-md);padding:14px 14px 12px;}
[data-testid="stVerticalBlock"]:has([data-testid="stTimeInput"]) [data-testid="stMarkdownContainer"] p:first-child{font-size:15px;font-weight:650;color:var(--text);letter-spacing:-.01em;margin-bottom:.35rem;}
[data-testid="stVerticalBlock"]:has([data-testid="stTimeInput"]) [data-testid="stMarkdownContainer"] strong{color:var(--text);font-weight:650;}
/* KPI cards — high */
[data-testid="stMetric"]{box-shadow:0 1px 2px rgba(26,31,54,.04),0 4px 10px rgba(26,31,54,.05);border-color:#EAEDF3;height:100%;}
[data-testid="stMetricValue"]{font-size:32px !important;font-weight:680 !important;letter-spacing:-.026em !important;color:#0F1426 !important;line-height:1.05;margin-top:4px !important;font-feature-settings:"tnum" 1,"ss01" 1;}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] p{color:#7A828F !important;letter-spacing:.06em !important;font-size:11px !important;margin-bottom:2px;}
/* KPI cards — medium */
[data-testid="stMetric"]::before{transform:scaleY(1);opacity:.16;width:3px;}
[data-testid="stMetric"]:hover::before{transform:scaleY(1);opacity:1;}
/* spacing — medium */
[data-testid="stMain"] [data-testid="stHorizontalBlock"]{gap:16px !important;}
[data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]){margin-bottom:16px;align-items:stretch;}
[data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stColumn"]{gap:0;}
/* map frame — medium */
[data-testid="stIFrame"]{box-shadow:0 1px 3px rgba(26,31,54,.06),0 10px 26px rgba(26,31,54,.08) !important;border-color:#E6E9EF !important;border-radius:16px !important;}
/* map frame — medium */
[data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stIFrame"]){align-items:flex-start;}
[data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stIFrame"]) h3:first-child{margin-top:0 !important;line-height:1.15;}
/* tabs — medium */
[data-baseweb="tab-list"]{background:#F1F3F8;border-color:#E6E9EF;padding:6px;gap:6px;}
[data-baseweb="tab-list"] button[role="tab"]{padding:8px 18px !important;}
[data-baseweb="tab-list"] button[role="tab"][aria-selected="true"]{background:#FFFFFF !important;box-shadow:0 1px 2px rgba(26,31,54,.05),0 2px 6px rgba(26,31,54,.06) !important;border-color:#E2E5EC !important;}
/* color — medium */
[data-testid="stMain"] h1,[data-testid="stMain"] h2,[data-testid="stMain"] h3{color:#0F1426;}
[data-testid="stMain"] p,[data-testid="stMain"] li,[data-testid="stMain"] [data-testid="stMarkdownContainer"] p{color:#454C5C;}
/* header — medium */
.foc-appbar{margin:0 0 16px 0;padding:20px 24px;box-shadow:0 1px 3px rgba(26,31,54,.05),0 10px 28px rgba(26,31,54,.08);border-color:#EAEDF3;}
.foc-appbar .foc-title{font-size:21px;letter-spacing:-.025em;color:#0F1426;line-height:1.15;}
.foc-appbar .foc-titles{gap:1px;}
.foc-appbar::after{background:radial-gradient(520px 150px at 94% -50%,rgba(99,91,255,.14),transparent 72%);}
.foc-appbar .foc-logo{box-shadow:0 4px 12px rgba(99,91,255,.34),inset 0 1px 0 rgba(255,255,255,.25);}
[data-baseweb="tab-list"]{margin-bottom:1rem;}
/* status-pill — low */
.foc-appbar .foc-badge{font-size:11px;letter-spacing:.06em;padding:5px 12px;background:linear-gradient(180deg,#EEF8F1,var(--c-success-bg));box-shadow:inset 0 0 0 1px rgba(31,146,84,.06);}
.foc-appbar .foc-dot{animation:focPulse 2.4s var(--ease) infinite;}
@keyframes focPulse{0%,100%{box-shadow:0 0 0 0 rgba(31,146,84,.30);}50%{box-shadow:0 0 0 4px rgba(31,146,84,0);}}
/* ===== Disposition trio — semantic traffic-light (via st-key) ===== */
.st-key-foc_signed button{ color:#13794B !important; border-color:#A7E0C4 !important; background:#EBFBF2 !important; font-weight:560 !important; }
.st-key-foc_signed button:hover{ background:#1F9254 !important; border-color:#1F9254 !important; color:#FFFFFF !important; box-shadow:0 4px 12px rgba(31,146,84,.32) !important; }
.st-key-foc_warm button{ color:#9A5108 !important; border-color:#F1CE9A !important; background:#FDF5E9 !important; font-weight:560 !important; }
.st-key-foc_warm button:hover{ background:#B25E09 !important; border-color:#B25E09 !important; color:#FFFFFF !important; box-shadow:0 4px 12px rgba(178,94,9,.30) !important; }
.st-key-foc_rejected button{ color:#B3284B !important; border-color:#F3B9C8 !important; background:#FCEDF1 !important; font-weight:560 !important; }
.st-key-foc_rejected button:hover{ background:#CD3D64 !important; border-color:#CD3D64 !important; color:#FFFFFF !important; box-shadow:0 4px 12px rgba(205,61,100,.30) !important; }
</style>""", unsafe_allow_html=True)
st.markdown("""<div class="foc-appbar">
  <div class="foc-logo">
    <svg width="24" height="24" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <path d="M20 9.5c-4.5 0-8.1 3.5-8.1 7.9 0 5.6 7.1 11.7 7.7 12.2a.6.6 0 0 0 .8 0c.6-.5 7.7-6.6 7.7-12.2 0-4.4-3.6-7.9-8.1-7.9Z" fill="#FFFFFF" fill-opacity="0.96"/>
      <circle cx="20" cy="17.2" r="3.3" fill="#635BFF"/>
    </svg>
  </div>
  <div class="foc-titles">
    <span class="foc-title">Field Operations Center</span>
    <span class="foc-tag">Route optimization &amp; field-sales command — real-time decision support</span>
  </div>
  <span class="foc-badge"><span class="foc-dot"></span>OPERATIONAL</span>
</div>""", unsafe_allow_html=True)


def _coerce(v):
    """gspread get_all_records gibi: sayisal stringi int/float'a cevir, digerleri str."""
    if v is None or v == "":
        return ""
    try:
        return int(v)
    except (TypeError, ValueError):
        pass
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


class LocalCSVWorksheet:
    """
    gspread Worksheet arayuzunun mvrp.py'de kullanilan alt kumesini (get_all_records,
    update_cell, batch_update) yerel bir CSV uzerinde taklit eder. Hucre adresleme
    gspread ile ozdes: 1-indeksli, satir 1 = baslik satiri (header). Her yazma
    diske kalici olarak islenir.
    """
    def __init__(self, path):
        self.path = path
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
        except FileNotFoundError:
            raise
        except Exception as e:   # bozuk/kilitli/yarim-yazilmis CSV -> net hata
            raise RuntimeError(
                f"Veri dosyası okunamadı ({self.path}): {e}"
            ) from e
        self.header = rows[0] if rows else []
        self.rows   = [r for r in rows[1:]] if len(rows) > 1 else []

    def _save(self):
        # ATOMIK yazma: once .tmp'ye yaz, sonra os.replace ile yer degistir.
        # Boylece yazma sirasinda cokme/kesinti YARIM-yazilmis bir CSV birakmaz
        # (saha geri bildirimi sirasinda veri bozulmasini onler).
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.header)
            for r in self.rows:
                w.writerow(r + [""] * (len(self.header) - len(r)))
        os.replace(tmp, self.path)

    def get_all_records(self):
        out = []
        for row in self.rows:
            row = row + [""] * (len(self.header) - len(row))
            out.append({h: _coerce(v) for h, v in zip(self.header, row)})
        return out

    def _set_cell(self, row, col, value):
        """Hucreyi BELLEKTE guncelle (diske YAZMAZ)."""
        ridx, cidx = row - 2, col - 1          # row 1 = header
        while ridx >= len(self.rows):
            self.rows.append([""] * len(self.header))
        r = self.rows[ridx]
        if len(r) < len(self.header):
            r += [""] * (len(self.header) - len(r))
        r[cidx] = "" if value is None else str(value)

    def update_cell(self, row, col, value):
        self._set_cell(row, col, value)
        self._save()

    def batch_update(self, updates):
        # TUM hucreleri bellekte degistir, sonra TEK SEFER diske yaz. Eskiden her
        # hucre icin ayri _save (ayri atomik os.replace) yapiliyordu; CALCULATE'in
        # N atamasinda bu hem yavasti hem de Windows'ta hizli ardisik os.replace
        # kilitlenmesine yol acabiliyordu. Tek yazma daha hizli ve guvenli.
        for u in updates:
            row, col = gspread.utils.a1_to_rowcol(u["range"])
            self._set_cell(row, col, u["values"][0][0])
        self._save()


class LocalCSVClient:
    """gspread Client tarafini taklit eder: open(name).get_worksheet(idx)."""
    def __init__(self, path):
        self.path = path

    def open(self, name):
        return self

    def get_worksheet(self, idx):
        return LocalCSVWorksheet(self.path)


# ─────────────────────────────────────────────
# 2. HELPER FUNCTIONS
# ─────────────────────────────────────────────
@st.cache_resource
def connect_db():
    if USE_LOCAL_CSV:
        return LocalCSVClient(LOCAL_CSV_PATH)
    flow = InstalledAppFlow.from_client_secrets_file(KEY_PATH, SCOPES)
    creds = flow.run_local_server(port=8080)
    return gspread.authorize(creds)


def convert_time_to_minutes(time_str):
    try:
        if pd.isna(time_str) or str(time_str).strip() == "":
            return None
        h, m = map(int, str(time_str).split(":"))
        return h * 60 + m
    except Exception:
        return None


def is_valid_time_format(time_str):
    return bool(re.match(r"^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$", str(time_str)))


def haversine(lat1, lon1, lat2, lon2):
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi    = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@st.cache_data(show_spinner=False)
def geocode_address(address, retries=2):
    """Adresi Nominatim (OSM) ile geocode et. SAGLAM: TUM geopy hatalarini
    (timeout, 429 rate-limit/unavailable, servis hatasi) ve beklenmedik
    istisnalari yakalar -> uygulamayi ASLA cokertmez, sadece (None, None, None)
    doner. 429/servis hatasinda Nominatim'in 1 istek/sn politikasina uygun
    sekilde geri cekilip yeniden dener. Cevrimdisi/ulasilamaz ise kullanici
    depoyu manuel KOORDINATLA girebilir (bkz. sidebar)."""
    geolocator = Nominatim(user_agent="field_operations_center", timeout=10)
    for attempt in range(retries + 1):
        try:
            location = geolocator.geocode(address)
            if location:
                return location.latitude, location.longitude, location.address
            return None, None, None
        except (GeocoderTimedOut, GeocoderUnavailable, GeocoderServiceError):
            if attempt < retries:
                time.sleep(1.0 + attempt)   # 1 req/sn politikasi + artan backoff
                continue
            return None, None, None
        except Exception:
            # ag/DNS/SSL vb. beklenmedik hata: cevrimdisi gibi davran, cokme yok.
            return None, None, None
    return None, None, None


def clear_past_appointments():
    today = date.today().isoformat()
    if "appointments" in st.session_state:
        st.session_state.appointments = {
            k: v
            for k, v in st.session_state.appointments.items()
            if v.get("date", "") >= today
        }


# ── 5.2.3: Prize Weight Calibration ──────────────────────────────────────────
def compute_priority_penalty(row, status_col, visit_col, base_M=200_000):
    """
    WPC-MVRP-TW: node-specific disjunction penalty.
    Higher priority -> higher penalty -> solver avoids dropping this node.

    OLCEKLEME NOTU (numerical stability):
      Ceza, mesafe ile AYNI birimde (metre) ve ayni buyukluk mertebesinde
      tutulur. base_M = 200,000 m (= 200 km esdeger), tipik gunluk rota
      mesafesinin (~100-150 km) yaklasik 1.5-2 katidir. Bu, bir musteriyi
      dusurmenin maliyetini onu ziyaret etmenin marjinal maliyetinden
      yuksek kilar (boylece solver mumkun oldukca ziyaret eder) AMA mesafe
      terimini "yuvarlama hatasi" mertebesine indirmez. Eski 10,000,000'luk
      deger, mesafeye gore 600x buyuk olup Big-M scaling/round-off riski
      tasiyordu; 200,000 bu riski ortadan kaldirir.

    Katsayilar gercek Google Places verisi (60 Cankaya restorani) ile eslestirilen
    Kaptin Kaptin saha pilot logundan (312 ziyaret) OLS regresyonu ile turetilmistir
    (R^2 = 0.55, dokuz katsayinin sekizi p < 0.05).

    Regresyon modeli:
      SURE = b0 + b1*RATING + b2*log(YORUM) + b3*PAHALI + b4*COK_PAHALI
           + b5*ZIYARET_NO + b6*ZIYARET_NO^2 + b7*D_SICAK + b8*D_OLUMSUZ

    Turetilen katsayilar (EV = E[sure] x P(donusum|status) oranlarindan):
      status_mult(SICAK)  = 4.43 ~ 4.0   [b7=+8.57 dk, p<0.001]
      status_mult(OLUMSUZ)= 0.12          [b8=-19.94 dk, p<0.001]
      visit response      : CONCAVE (Sales Call Response Function)
        b5=+9.63 (p<0.001), b6=-1.20 (p<0.001) -> tepe v*=4.01 ziyaret

    Sales Call Response Function (Lodish 1971; Zoltners & Sinha 2005):
      Ilk ziyaretler iliski kurar ve degeri artirir (engagement momentum);
      ancak 4. ziyaretten sonra (kapanma gerceklesmemisse) ek ziyaretin
      marjinal degeri AZALIR. Iki bagimsiz testle kanitlanmistir:
        (a) Sure OLS regresyonu: ZIYARET_NO^2 = -1.20 (p<0.001), tepe v*=4.01
        (b) Olumlu-sonuc lojistik regresyonu: b_ziyaret=+1.09 (p<0.001),
            b_ziyaret^2=-0.13 (p<0.001), tepe v*=4.08
      Iki modelin ayni tepe noktasi vermesi konverjant gecerlilik saglar.
      Engagement primi: ilk ziyaret vs erken tekrar (2-4) olumlu olma
      orani +27.4 puan artar (iki-oran z-testi: z=3.83, p<0.001).
      Referans: Morgan & Hunt (1994) commitment-trust theory.

    Priority factors:
      - Status: SICAK -> 4.0x, OLUMSUZ -> 0.10x, notrol -> 1.0x
      - Visit : ters-U, tepe ~4. ziyaret, sonra azalir
    """
    status = str(row.get(status_col, "")).upper()
    if "SICAK" in status:
        status_mult = 4.0
    elif "OLUMSUZ" in status:
        status_mult = 0.10
    else:
        status_mult = 1.0

    try:
        visits = int(row.get(visit_col, 0) or 0)
    except (ValueError, TypeError):
        visits = 0

    # CONCAVE visit response: visit_mult = 1 + 0.18*v - 0.023*v^2
    # Tepe noktasi v* = 0.18/(2*0.023) = 3.91 (regresyon ile birebir uyumlu).
    # 4. ziyaretten sonra marjinal deger azalir; min 0.5 ile sinirlandirilir.
    v = min(visits, 8)
    visit_mult = max(0.5, 1.0 + 0.18 * v - 0.023 * v * v)

    return int(base_M * status_mult * visit_mult)


# ── 5.2.2: Real-Time Traffic Data Integration ─────────────────────────────────
def fetch_ors_matrix(nodes_df, api_key, service_time_min=20):
    """
    Fetch road-network distance and duration matrix from OpenRouteService.
    Returns (dist_matrix_m, time_matrix_min) or (None, None) on failure.
    Haversine is used as fallback when this returns None.
    """
    coords = [[float(row["Lon"]), float(row["Lat"])] for _, row in nodes_df.iterrows()]
    url = "https://api.openrouteservice.org/v2/matrix/driving-car"
    headers = {"Authorization": api_key, "Content-Type": "application/json"}
    body = {"locations": coords, "metrics": ["distance", "duration"], "units": "m"}
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=60)
        if resp.status_code == 200:
            data = resp.json()
            dist_m = data.get("distances")
            dur_s  = data.get("durations")
            if dist_m and dur_s:
                n = len(dist_m)
                time_min = [
                    [
                        int(dur_s[i][j] / 60) + (service_time_min if i != j else 0)
                        for j in range(n)
                    ]
                    for i in range(n)
                ]
                return dist_m, time_min
        else:
            st.warning(f"ORS API error {resp.status_code}: {resp.text[:200]}")
    except Exception as exc:
        st.warning(f"ORS request failed: {exc}")
    return None, None


# ── Core optimizer (refactored for reuse across tabs) ─────────────────────────
def run_optimization(
    route_df,
    num_vehicles,
    all_reps,
    work_start_m,
    work_end_m,
    delta_min=30,
    lambda_coef=100,
    base_M=200_000,   # metre olceginde ceza (bkz. compute_priority_penalty olcekleme notu)
    time_limit=15,
    dist_matrix=None,
    time_matrix=None,
    use_weighted_penalties=False,
    status_col=None,
    visit_col=None,
    veh_start_m=None,
):
    """
    PC-MVRP-TW core solver.

    Returns:
        routes_dict  : {rep_name: DataFrame}
        dropped_list : [location_name, ...]
        solve_time_s : float
        total_dist_m : float
    """
    num_nodes = len(route_df)
    rand_col  = "Randevu_Saati"
    t0 = time.time()

    # Her satıcı kendi depot node'undan başlar/biter (node 0..K-1)
    starts  = list(range(num_vehicles))
    ends    = list(range(num_vehicles))
    manager = pywrapcp.RoutingIndexManager(num_nodes, num_vehicles, starts, ends)
    routing = pywrapcp.RoutingModel(manager)

    # Distance callback — road matrix if available, else Haversine
    if dist_matrix is not None:
        _dm = dist_matrix
        def dist_fn(fi, ti):
            return int(_dm[manager.IndexToNode(fi)][manager.IndexToNode(ti)])
    else:
        _rd = route_df
        def dist_fn(fi, ti):
            n1 = manager.IndexToNode(fi)
            n2 = manager.IndexToNode(ti)
            return int(haversine(
                float(_rd.loc[n1, "Lat"]), float(_rd.loc[n1, "Lon"]),
                float(_rd.loc[n2, "Lat"]), float(_rd.loc[n2, "Lon"]),
            ))

    dist_cb = routing.RegisterTransitCallback(dist_fn)
    routing.SetArcCostEvaluatorOfAllVehicles(dist_cb)

    # ── DUGUM-BAGIMLI SERVIS SURESI (regresyon-optimizasyon baglantisi) ──────
    # Bolum 4.2'deki OLS regresyonu, gorusme suresinin musteri durumuna gore
    # anlamli sekilde degistigini gosterir (D_SICAK = +8.6 dk, D_OLUMSUZ = -19.9 dk;
    # p<0.01). Bu bulgu optimizasyon modeline DOGRUDAN beslenir: her musteri
    # icin sabit s=20 yerine, durumuna gore ampirik ortalama servis suresi s_i
    # kullanilir (Tablo 3 gozlemlenen ortalamalari, yuvarlanmis):
    #   SICAK ~ 60 dk, notrol ~ 45 dk, OLUMSUZ(erken) ~ 35 dk, depot = 0.
    def _service_min(node_idx):
        if node_idx < num_vehicles:   # depot dugumleri
            return 0
        stat = str(route_df.loc[node_idx, status_col]).upper() if status_col else ""
        if "SICAK" in stat:
            return 60
        if "OLUMSUZ" in stat:
            return 35
        return 45   # notrol / bilinmeyen

    # Time callback
    # SEYAHAT HIZI: Yol-agi verisi (ORS) yoksa sehir-ici ort. hiz UNIFORM 30 km/h
    # (= 500 m/dk); seyahat suresi = mesafe_m / 500. Servis suresi s_i yukarida
    # durum-bagimli hesaplanir. Sabit-hiz varsayimi bir basitlestirmedir (Limitations).
    if time_matrix is not None:
        _tm = time_matrix
        def time_fn(fi, ti):
            n2 = manager.IndexToNode(ti)
            return int(_tm[manager.IndexToNode(fi)][n2]) - 20 + _service_min(n2)
    else:
        _rd2 = route_df
        def time_fn(fi, ti):
            n1 = manager.IndexToNode(fi)
            n2 = manager.IndexToNode(ti)
            d = haversine(
                float(_rd2.loc[n1, "Lat"]), float(_rd2.loc[n1, "Lon"]),
                float(_rd2.loc[n2, "Lat"]), float(_rd2.loc[n2, "Lon"]),
            )
            return int(d / 500) + _service_min(n2)   # 30 km/h + durum-bagimli servis

    time_cb = routing.RegisterTransitCallback(time_fn)
    routing.AddDimension(time_cb, 60, work_end_m, False, "Time")
    time_dim = routing.GetDimensionOrDie("Time")

    # Per-arac vardiya baslangici: kapali-dongu yeniden optimizasyonda her
    # satici icin DINAMIK origin saati (o anki saat) beslenebilir. veh_start_m
    # verilmezse tum araclar ortak work_start_m'den baslar (sabah plani).
    for v in range(num_vehicles):
        sv = work_start_m
        if veh_start_m is not None and v < len(veh_start_m) and veh_start_m[v] is not None:
            sv = max(work_start_m, min(int(veh_start_m[v]), work_end_m))
        time_dim.CumulVar(routing.Start(v)).SetMin(sv)
        time_dim.CumulVar(routing.End(v)).SetMax(work_end_m)

    # Load-balancing dimension (GlobalSpanCostCoefficient = λ)
    # NOT: Yapay bir ust-sinir (Q_k) DAYATILMAZ. Bir aracin ziyaret sayisi
    # zaten (i) calisma saati / zaman penceresi ve (ii) lambda span-cost
    # tarafindan dogal olarak sinirlanir. Onceki surumdeki
    # max_visits = ceil(|N|/K)+3 yapay kisiti, dar bolgelerde mesai icinde
    # daha cok ziyaret yapabilecek bir araci gereksiz yere engelliyordu;
    # kaldirilmistir. Kapasite, etkin olarak sinirsiz (active_count) verilir,
    # boylece dimension yalnizca yuk-dengeleme span maliyeti icin kullanilir.
    active_count = num_nodes - num_vehicles
    load_cb      = routing.RegisterTransitCallback(lambda fi, ti: 1)
    routing.AddDimensionWithVehicleCapacity(
        load_cb, 0, [active_count] * num_vehicles, True, "Load"
    )
    routing.GetDimensionOrDie("Load").SetGlobalSpanCostCoefficient(lambda_coef)

    # Time windows + Prize-Collecting disjunctions (depot nodes atlanır)
    for node in range(num_vehicles, num_nodes):
        index = manager.NodeToIndex(node)

        mandatory = route_df.loc[node, "_mandatory_rep"]
        if mandatory and mandatory in all_reps:
            # NOT: ortools 9.15'te SetAllowedVehiclesForIndex'in Python binding'i
            # bozuk (absl::Span typemap her girdiyi reddediyor -> TypeError, tum
            # uygulama coker). Esdeger ve calisan yol: dugumun arac (VehicleVar)
            # karar degiskenini kisitla. -1 degerini birak ki dugum hala prize-
            # collecting disjunction ile DUSURULEBILIR kalsin.
            routing.VehicleVar(index).SetValues([-1, all_reps.index(mandatory)])

        appt_mins = convert_time_to_minutes(route_df.loc[node, rand_col])
        # 00:00 randevu (appt_mins == 0) "randevu yok" sayilmamali; bos hucre
        # convert_time_to_minutes'tan zaten None doner, bu yuzden 'is not None'.
        if appt_mins is not None:
            time_dim.CumulVar(index).SetRange(
                max(work_start_m, appt_mins - delta_min),
                min(work_end_m,   appt_mins + delta_min),
            )
        else:
            time_dim.CumulVar(index).SetRange(work_start_m, work_end_m)

        # 5.2.3: weighted vs uniform penalty
        if use_weighted_penalties and status_col and visit_col:
            pen = compute_priority_penalty(route_df.loc[node], status_col, visit_col, base_M)
        else:
            pen = base_M
        routing.AddDisjunction([index], pen)

    search_p = pywrapcp.DefaultRoutingSearchParameters()
    search_p.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_p.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_p.time_limit.seconds = time_limit
    # NOT (tekrarlanabilirlik): GLS rastgele perturbasyonlar kullanir, cozum
    # kosular arasi biraz degisebilir. Sabit bir random_seed denendi ANCAK kisa
    # saha-butcesinde belirli tohumlar (olcum: seed=42) GLS'i cozumun cogunu
    # DUSUREN kotu bir lokal-optimuma kilitledi; bu yuzden global tohum
    # KULLANILMIYOR. Raporlanan analiz sayilarinin determinismi icin dogru yol,
    # analiz sekmelerinde daha uzun butce / coklu-tohum ortalamasi veya
    # solution_limit kullanmaktir (bkz. EVALUATION_REPORT -> Future Work).

    solution   = routing.SolveWithParameters(search_p)
    solve_time = time.time() - t0

    if not solution:
        return None, [], solve_time, 0.0

    dropped = [
        route_df.loc[manager.IndexToNode(i), "Mekan_Ismi"]
        for i in range(routing.Size())
        if not routing.IsStart(i)
        and not routing.IsEnd(i)
        and solution.Value(routing.NextVar(i)) == i
    ]

    routes     = {}
    total_dist = 0.0
    for v, rep in enumerate(all_reps):
        idx_r    = routing.Start(v)
        node_ids = []
        while not routing.IsEnd(idx_r):
            node_ids.append(manager.IndexToNode(idx_r))
            idx_r = solution.Value(routing.NextVar(idx_r))

        depot_name = route_df.loc[v, "Mekan_Ismi"]   # "🏠 RepAdi"
        clean = [i for i in node_ids if route_df.loc[i, "Mekan_Ismi"] not in dropped]
        routes[rep] = route_df.loc[clean].reset_index(drop=True)

        for j in range(len(clean) - 1):
            n1, n2 = clean[j], clean[j + 1]
            if dist_matrix is not None:
                total_dist += dist_matrix[n1][n2]
            else:
                total_dist += haversine(
                    float(route_df.loc[n1, "Lat"]), float(route_df.loc[n1, "Lon"]),
                    float(route_df.loc[n2, "Lat"]), float(route_df.loc[n2, "Lon"]),
                )

    return routes, dropped, solve_time, total_dist


def record_live_origin(target_name):
    """
    Kapali-dongu DINAMIK ORIGIN kaydi (Bolum 4.6.2).

    Saha temsilcisi bir musteride sonuc girdiginde (SIGNED/WARM/REJECTED):
      (1) Musteriyi 'bugun servis edildi' olarak isaretle -> gunun kalaninda
          yeniden planlamaya GIRMEZ (zaten gidilen mahalleye geri cagri yok).
      (2) Saticinin CANLI origin'ini kaydet: artik sabah deposunda degil, az
          once ziyaret ettigi musterinin konumundadir ve saat o anki saattir.
          Bir sonraki yeniden optimizasyon bu konum/saatten baslar.

    Bu, naif kapali-dongu sistemlerin sessiz hatasini (bayat origin'den
    yeniden cozme -> uygulanamaz rota) onler. Uretimde son-ziyaret konumu
    mobil uygulamadan akan canli GPS koordinati ile degistirilir; ayni
    depot-atama kanali kullanilir.
    """
    st.session_state.visited_today[target_name] = date.today().isoformat()
    for rep, df_r in st.session_state.get("optimal_routes", {}).items():
        m = df_r[df_r["Mekan_Ismi"] == target_name]
        if not m.empty:
            now = datetime.now()
            st.session_state.rep_live_origin[rep] = {
                "lat":     float(m.iloc[0]["Lat"]),
                "lon":     float(m.iloc[0]["Lon"]),
                "time_m":  now.hour * 60 + now.minute,
                "address": f"live @ {target_name}",
            }
            break


# ─────────────────────────────────────────────
# 2.5 KALICI SAHA DURUMU (disk persistence)
# ─────────────────────────────────────────────
# Yalnizca PROGRAMATIK olarak yazilan saha-kritik anahtarlar kalicilastirilir.
# Widget'a bagli anahtarlar (calisma saatleri, ORS/penalty/retry checkbox'lari)
# Streamlit tarafindan yonetildigi icin DISARIDA tutulur.
_PERSIST_KEYS = [
    "sales_reps_list", "rep_depots", "appointments",
    "dropped_locations", "is_optimized", "visited_today",
    "rep_live_origin", "last_solve_time", "last_total_dist_km",
    "last_backfill_count",
]


def _json_default(o):
    # numpy skalerlerini (np.int64/np.float64) yerel Python tipine cevir
    if hasattr(o, "item"):
        try:
            return o.item()
        except Exception:
            pass
    return str(o)


def save_field_state():
    """Saha durumunu STATE_PATH'e yaz. Kalicilik bir kolayliktir; hata olursa
    uygulamayi BOZMAZ (sessizce gec)."""
    try:
        data = {k: st.session_state.get(k) for k in _PERSIST_KEYS}
        # Yalnizca GERCEK ekip uyelerinin depolarini kalicilastir. Scalability
        # analizi K>mevcut-rep oldugunda gecici 'Rep_N' yer tutuculari ekler;
        # bunlar persistence'a (ve dolayisiyla saha ekibine) SIZMAMALIDIR.
        _reps = set(st.session_state.get("sales_reps_list", []) or [])
        if isinstance(data.get("rep_depots"), dict):
            data["rep_depots"] = {r: v for r, v in data["rep_depots"].items()
                                  if r in _reps}
        routes = st.session_state.get("optimal_routes", {}) or {}
        data["optimal_routes"] = {
            rep: df.to_dict("records") for rep, df in routes.items()
            if rep in _reps
        }
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, default=_json_default)
        os.replace(tmp, STATE_PATH)   # atomik degis-tokus
    except Exception:
        pass


def load_field_state():
    """STATE_PATH'teki saha durumunu session_state'e geri yukle (varsa)."""
    if not os.path.exists(STATE_PATH):
        return
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return
    for k in _PERSIST_KEYS:
        if k in data and data[k] is not None:
            st.session_state[k] = data[k]
    routes = data.get("optimal_routes") or {}
    st.session_state.optimal_routes = {
        rep: pd.DataFrame(recs) for rep, recs in routes.items()
    }
    # Yalnizca BUGUNE ait 'visited_today' kayitlarini koru; eski gunun servis
    # ettikleri bugunku rotayi gereksiz dislamasin.
    today = date.today().isoformat()
    vt = st.session_state.get("visited_today") or {}
    st.session_state.visited_today = {k: v for k, v in vt.items() if v == today}


# ─────────────────────────────────────────────
# 3. INITIALIZE SESSION STATE
# ─────────────────────────────────────────────
defaults = {
    "df_memory":             pd.DataFrame(),
    "update_data":           True,
    "optimal_routes":        {},
    "dropped_locations":     [],
    "is_optimized":          False,
    "appointments":          {},
    "start_lat":             None,
    "start_lon":             None,
    "start_address_display": "",
    "sales_reps_list":       [],
    "rep_depots":            {},   # {rep_name: {"lat":..,"lon":..,"address":..}}
    # New fields
    "last_solve_time":       None,
    "last_total_dist_km":    None,
    "sensitivity_results":   None,
    "scalability_results":   None,
    "ors_api_key":           "",
    "use_ors":               False,
    "use_weighted_penalties": False,
    # ── Yonetici-modu yapilandirma degerleri (saha modunda gizli; varsayilan
    #    kullanilir). Widget anahtarlari olarak da kullanilir.
    "cfg_work_start":   9,
    "cfg_work_end":     17,
    "cfg_delta_min":    30,
    "cfg_lambda_coef":  100,
    "cfg_live_budget":  6,    # canli CALCULATE/yeniden-rota solver butcesi (sn)
    "auto_reoptimize":        False,   # REJECTED/SIGNED sonrasi otomatik yeniden rota
    "reopt_message":          "",      # kullaniciya bilgi mesaji
    "last_backfill_count":    None,    # son re-opt'ta bosalan zamana eklenen yeni isletme
    # ── Kapali-dongu DINAMIK ORIGIN (Bolum 4.6.2) ──────────────────────────
    # Saha geri bildiriminden sonra yeniden optimizasyon, saticinin SABAH
    # deposundan degil, o an bulundugu KONUMDAN ve o anki SAATTEN baslamalidir
    # (aksi halde "isinlanma": gecmiste birakilan bir mahalleye geri cagri).
    "rep_live_origin":        {},   # {rep: {"lat","lon","time_m","address"}}
    "visited_today":          {},   # {location_name: date_iso}  bugun servis edilenler
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Kalici saha durumunu ILK yuklemede diskten geri yukle: yenileme / baglanti
# kopmasi / sunucu restart sonrasi ekip, depolar, randevular ve rotalar korunur.
# Sonraki rerun'larda session_state zaten gerceginsin kaynagidir, tekrar yuklenmez.
if not st.session_state.get("_field_state_loaded"):
    load_field_state()
    st.session_state["_field_state_loaded"] = True

clear_past_appointments()

# Her render'de guncel durumu diske yaz. Tum saha mutasyonlari (rep/depot/randevu
# ekleme, CALCULATE, SIGNED/WARM/REJECTED) st.rerun ile bir sonraki render'i
# tetikledigi icin, o render'in basindaki bu cagri mutasyonlari kalicilastirir.
save_field_state()

# ─────────────────────────────────────────────
# 4. MAIN APPLICATION
# ─────────────────────────────────────────────
try:
    client    = connect_db()
    sheet_obj = client.open(SPREADSHEET_NAME).get_worksheet(0)

    if st.session_state.update_data:
        st.session_state.df_memory   = pd.DataFrame(sheet_obj.get_all_records())
        st.session_state.update_data = False

    df           = st.session_state.df_memory.copy()
    status_col   = df.columns[5]
    rand_col     = "Randevu_Saati"
    visit_col    = "Ziyaret_Sayisi"
    assigned_col = "Atanan_Satisci"

    # Hedefleme anahtari Mekan_Ismi'dir (row_idx, visited_today, atama hepsi buna
    # dayanir). Iki ayni isimli mekan olsaydi yanlis DB satirina yazilabilir veya
    # her iki dublikat birden dislanabilirdi. Mevcut veri benzersizdir; yine de
    # gelecekteki dublikat riskine karsi operatoru uyar (denetim bug #4).
    if "Mekan_Ismi" in df.columns and df["Mekan_Ismi"].duplicated().any():
        _dups = df.loc[df["Mekan_Ismi"].duplicated(), "Mekan_Ismi"].unique()
        st.sidebar.warning(
            "⚠️ Tekrarlanan mekan adı tespit edildi: "
            + ", ".join(map(str, _dups[:5]))
            + " — saha geri bildirimi yanlış satıra yazabilir. Adları benzersizleştirin."
        )

    # Aktif lokasyon filtresi — kalibrasyon kuralları:
    # 1. IMZALANDI → zaten kapandı, rota dışı.
    # 2. OLUMSUZ (reddedilen) → VARSAYILAN olarak rota dışı. Bir nokta saha
    #    geri bildiriminde reddedildiyse, o noktayi sonraki/yeniden rota
    #    hesaplarinda tekrar rotaya SOKMAYIZ (kullanici beklentisi). Aksi halde
    #    eski sheet'te OLUMSUZ isaretli noktalar her hesaplamada yeniden rotaya
    #    sizar.
    # 3. (Istege bagli) "🔁 Reddedilenleri tekrar dene" anahtari ACIKSA, rapor
    #    Bolum 4.2.5'teki churn politikasi devreye girer: yalnizca 3+ ziyaretli
    #    OLUMSUZ kalici dislanir, <3 ziyaretliler zamanlama sorunu olabilir
    #    diye yeniden degerlendirilir.
    visits_numeric = pd.to_numeric(df[visit_col], errors="coerce").fillna(0)
    is_imzali      = df[status_col].astype(str).str.contains("IMZAL", na=False)
    is_olumsuz     = df[status_col].astype(str).str.contains("OLUMSUZ", na=False)
    if st.session_state.get("retry_rejected", False):
        exclude_rejected = is_olumsuz & (visits_numeric >= 3)   # churn: sadece 3+
    else:
        exclude_rejected = is_olumsuz                            # varsayilan: tumu
    active_df = df[~is_imzali & ~exclude_rejected].reset_index(drop=True)

    # ── SIDEBAR ──────────────────────────────────────────────────────────────
    st.sidebar.header("📋 Control Panel")

    # ── ROL / MOD ANAHTARI ───────────────────────────────────────────────────
    # Saha temsilcisi VARSAYILAN olarak sade bir arayuz gorur (rota + durum
    # isaretleme + gorevler). "Yonetici / Analist modu" ekip & depo kurulumu,
    # calisma saatleri, model parametreleri ve analiz araclarini (Sensitivity /
    # Scalability) acar. Hicbir sey silinmez; durum diske kaydedildigi icin
    # yonetici bir kez kurar, saha temsilcisi gun boyu kullanir.
    admin_mode = st.sidebar.toggle(
        "🔧 Yönetici / Analist modu", value=False, key="admin_mode",
        help="Ekip & depo kurulumu, çalışma saatleri, model parametreleri ve "
             "analiz araçlarını gösterir. Saha temsilcisi için KAPALI tutun.",
    )

    if st.sidebar.button("🔄 Refresh Data", use_container_width=True):
        st.session_state.update_data = True
        st.rerun()

    # ── EKIP & DEPO KURULUMU (saha temsilcisi kendi ekibini/deposunu kurar) ──
    # Saha temsilcisi rotasini kendisi hesaplayabilmeli; bu yuzden ekip, depo ve
    # calisma saatleri SAHA gorunumunde de gorunur. Yalnizca analist/arastirma
    # araclari (model parametreleri, ORS, Sensitivity/Scalability) Yonetici
    # modunda kalir.
    st.sidebar.markdown("---")
    st.sidebar.subheader("👥 Field Team")
    col_add1, col_add2 = st.sidebar.columns([3, 1])
    new_rep_input = col_add1.text_input(
        "Representative:", placeholder="Full Name",
        label_visibility="collapsed", key="new_rep_input"
    )
    if col_add2.button("➕", use_container_width=True):
        name = new_rep_input.strip()
        if name and name not in st.session_state.sales_reps_list:
            st.session_state.sales_reps_list.append(name)
            st.rerun()

    for rep in list(st.session_state.sales_reps_list):
        c_s, c_d = st.sidebar.columns([4, 1])
        c_s.caption(f"• {rep}")
        if c_d.button("✕", key=f"del_{rep}", help="Remove"):
            st.session_state.sales_reps_list.remove(rep)
            st.session_state.rep_depots.pop(rep, None)
            st.rerun()

        # Per-rep starting location
        dep_info = st.session_state.rep_depots.get(rep)
        label    = f"📍 {dep_info['address'][:35]}..." if dep_info else f"📍 {rep} — başlangıç noktası gir"
        with st.sidebar.expander(label, expanded=(dep_info is None)):
            # YONTEM 1 — adresten otomatik (cevrimici Nominatim).
            ra = st.text_input("Adres:", placeholder="Örn: Kızılay, Ankara",
                               key=f"rep_addr_{rep}", label_visibility="collapsed")
            if st.button("🔍 Bul", key=f"rep_find_{rep}", use_container_width=True):
                if ra.strip():
                    with st.spinner("Aranıyor..."):
                        rlat, rlon, raddr = geocode_address(ra.strip())
                    if rlat:
                        st.session_state.rep_depots[rep] = {"lat": rlat, "lon": rlon, "address": raddr}
                        st.rerun()
                    else:
                        st.error("Bulunamadı / çevrimdışı olabilir. Aşağıdan "
                                 "koordinat ile girebilirsiniz.")
                else:
                    st.warning("Adres girin.")

            # YONTEM 2 — manuel koordinat (CEVRIMDISI calisir; Nominatim'e
            # bagimli degil). Saha/baglanti sorunlarinda depo yine de kurulur.
            st.caption("— veya koordinatla (çevrimdışı) —")
            cla, clo = st.columns(2)
            mlat = cla.number_input("Enlem", value=39.920000, format="%.6f",
                                    key=f"rep_lat_{rep}", label_visibility="collapsed")
            mlon = clo.number_input("Boylam", value=32.850000, format="%.6f",
                                    key=f"rep_lon_{rep}", label_visibility="collapsed")
            if st.button("📍 Koordinatla Kaydet", key=f"rep_coord_{rep}",
                         use_container_width=True):
                st.session_state.rep_depots[rep] = {
                    "lat": float(mlat), "lon": float(mlon),
                    "address": f"({float(mlat):.5f}, {float(mlon):.5f})",
                }
                st.rerun()
            if dep_info:
                st.caption(f"✅ {dep_info['address'][:55]}")

    # "Haritada göster": birden fazla temsilci varsa secim; tek temsilci otomatik
    # secilir (saha modunda secime gerek kalmaz).
    display_options = (
        list(st.session_state.optimal_routes.keys())
        or st.session_state.sales_reps_list
    )
    if len(display_options) > 1:
        selected_rep = st.sidebar.selectbox("Show on map:", display_options)
    else:
        selected_rep = display_options[0] if display_options else None

    # ── CALISMA SAATLERI (saha temsilcisi ayarlar) ───────────────────────────
    delta_min   = int(st.session_state.cfg_delta_min)
    lambda_coef = int(st.session_state.cfg_lambda_coef)
    live_budget = int(st.session_state.cfg_live_budget)

    st.sidebar.markdown("---")
    st.sidebar.subheader("⏰ Working Hours")
    col_s1, col_s2 = st.sidebar.columns(2)
    work_start = col_s1.number_input("Start", min_value=6,  max_value=12, step=1, key="cfg_work_start")
    work_end   = col_s2.number_input("End",   min_value=13, max_value=22, step=1, key="cfg_work_end")

    # ── MODEL PARAMETRELERI & ORS (yalnizca Yonetici/Analist) ────────────────
    if admin_mode:
        st.sidebar.markdown("---")
        st.sidebar.subheader("⚙️ Model Parameters")
        delta_min   = st.sidebar.slider("δ — Appointment slack (min)", 10, 60, step=5, key="cfg_delta_min")
        lambda_coef = st.sidebar.slider("λ — Load-balance coefficient", 0, 500, step=25, key="cfg_lambda_coef")
        live_budget = st.sidebar.slider(
            "⚡ Canlı çözüm süresi (sn)", 2, 30, step=1, key="cfg_live_budget",
            help="Saha CALCULATE / yeniden-rota solver süre bütçesi. Düşük = daha hızlı yanıt.",
        )

        # 5.2.3: Weighted penalty toggle
        st.session_state.use_weighted_penalties = st.sidebar.checkbox(
            "🏆 Weighted penalties (WPC-MVRP-TW)",
            value=st.session_state.use_weighted_penalties,
            help="Priority-based M_i using status and visit frequency instead of uniform M=200k",
        )

        # Reddedilen (OLUMSUZ) musteri politikasi (churn, Bolum 4.2.5).
        st.sidebar.checkbox(
            "🔁 Reddedilenleri tekrar dene (OLUMSUZ <3 ziyaret)",
            value=st.session_state.get("retry_rejected", False),
            key="retry_rejected",
            help="Kapali: tum reddedilenler rota disi. Acik: yalnizca 3+ ziyaretli "
                 "reddedilenler kalici dislanir (churn kurali, Bolum 4.2.5).",
        )

        # 5.2.2: ORS traffic API
        st.sidebar.markdown("---")
        st.sidebar.subheader("🌐 Traffic API (ORS)")
        st.session_state.use_ors = st.sidebar.checkbox(
            "Use OpenRouteService distances",
            value=st.session_state.use_ors,
            help="Replace Haversine with real road-network distances. Requires an API key.",
        )
        if st.session_state.use_ors:
            st.session_state.ors_api_key = st.sidebar.text_input(
                "ORS API Key:", value=st.session_state.ors_api_key,
                type="password", key="ors_key_input"
            )

    work_start_m = work_start * 60
    work_end_m   = work_end   * 60

    # ── CALCULATE ASSIGNMENTS ─────────────────────────────────────────────────
    st.sidebar.markdown("---")
    _manual_calc = st.sidebar.button(
        "🚀 CALCULATE ASSIGNMENTS", type="primary", use_container_width=True
    )
    # Dinamik tetikleme: REJECTED/SIGNED sonrasi otomatik yeniden optimizasyon
    _auto_calc = st.session_state.auto_reoptimize
    st.session_state.auto_reoptimize = False   # tek seferlik tetik, hemen sifirla

    # Manuel "CALCULATE" = gunun SABAH plani: canli origin/ziyaret durumunu
    # sifirla, herkes sabah deposundan ve work_start saatinden baslar. Otomatik
    # (auto) yeniden optimizasyon ise gun-ici CANLI durumu korur (Bolum 4.6.2).
    if _manual_calc:
        st.session_state.rep_live_origin = {}
        st.session_state.visited_today   = {}

    # Bilgi mesajini yalnizca yeniden optimizasyon TAMAMLANDIKTAN sonraki
    # rerun'da goster (auto_calc tetiklenmedigi turda).
    if st.session_state.reopt_message and not _auto_calc:
        st.sidebar.success(st.session_state.reopt_message)
        st.session_state.reopt_message = ""

    if _manual_calc or _auto_calc:
        all_reps = st.session_state.sales_reps_list
        missing  = [r for r in all_reps if r not in st.session_state.rep_depots]
        if not all_reps:
            st.sidebar.error("Önce ekip üyesi ekle!")
        elif missing:
            st.sidebar.error(f"Başlangıç noktası girilmemiş: {', '.join(missing)}")
        elif active_df.empty:
            st.sidebar.error("No active locations found.")
        else:
            today        = date.today().isoformat()
            num_vehicles = len(all_reps)

            active_opt = active_df.copy()
            # Bugun zaten servis edilen musterileri gunun kalaninda yeniden
            # planlama disinda birak (Bolum 4.6.1: tamamlanan ziyaretler havuzdan
            # cikar, asla yeniden planlanmaz). Manuel sabah planinda visited_today
            # zaten yukarida temizlenmistir.
            if st.session_state.visited_today:
                active_opt = active_opt[
                    ~active_opt["Mekan_Ismi"].isin(st.session_state.visited_today)
                ].reset_index(drop=True)
            active_opt["_mandatory_rep"] = ""
            for appt in st.session_state.appointments.values():
                if (
                    appt.get("date") == today
                    and appt.get("location") in active_opt["Mekan_Ismi"].values
                    and appt.get("rep") in all_reps
                ):
                    idx = active_opt[active_opt["Mekan_Ismi"] == appt["location"]].index[0]
                    active_opt.loc[idx, rand_col]         = appt["time"]
                    active_opt.loc[idx, "_mandatory_rep"] = appt["rep"]

            # Her satıcı için ayrı depot node (node 0..K-1).
            # DINAMIK ORIGIN (Bolum 4.6.2): otomatik yeniden optimizasyonda, o
            # gun zaten saha geri bildirimi vermis bir satici icin baslangic,
            # sabah deposu degil son ziyaret KONUMU; vardiya baslangici da o anki
            # SAAT (time_m) olur. veh_start_m bu per-arac dinamik saatleri tutar.
            depot_rows  = []
            veh_start_m = []
            for rep in all_reps:
                live = st.session_state.rep_live_origin.get(rep) if _auto_calc else None
                if live:
                    lat, lon = live["lat"], live["lon"]
                    start_m  = live["time_m"]
                else:
                    dep      = st.session_state.rep_depots[rep]
                    lat, lon = dep["lat"], dep["lon"]
                    start_m  = work_start_m
                # NOT: depot dugumu downstream'de "🏠 " onekiyle taninir; canli
                # origin'de de bu onek korunur (yalniz koordinat/saat degisir).
                depot_rows.append({
                    "Mekan_Ismi":     f"🏠 {rep}",
                    "Lat":            lat,
                    "Lon":            lon,
                    rand_col:         f"{start_m // 60:02d}:{start_m % 60:02d}",
                    status_col:       "",
                    visit_col:        0,
                    "_mandatory_rep": "",
                })
                veh_start_m.append(start_m)
            route_df = pd.concat(
                [pd.DataFrame(depot_rows), active_opt], ignore_index=True
            )

            with st.status(
                f"🚗 Assigning {len(active_opt)} locations to {num_vehicles} reps...",
                expanded=True,
            ) as status_box:
                st.write(f"📦 {len(active_opt)} active locations — {num_vehicles} reps")

                dist_matrix = None
                time_matrix = None

                # 5.2.2: Fetch ORS matrix if enabled
                if st.session_state.use_ors and st.session_state.ors_api_key:
                    st.write("🌐 Fetching road-network matrix from OpenRouteService...")
                    dist_matrix, time_matrix = fetch_ors_matrix(
                        route_df[["Lat", "Lon"]], st.session_state.ors_api_key
                    )
                    if dist_matrix:
                        st.write("✅ ORS matrix loaded — using real road distances.")
                    else:
                        st.write("⚠️ ORS failed — falling back to Haversine.")

                st.write("🤖 Searching for optimal combination...")

                # ADAPTIF GLS ZAMAN BUTCESI:
                # GLS bir "anytime" algoritmadir; cozum kalitesi sabit bir butce
                # icinde monoton iyilesir. Kucuk problemlerde optimuma cok erken
                # ulastigi icin sabit buyuk bir limit (orn. 30 sn) bilgisayari
                # bosuna mesgul eder. Bu nedenle butce, aktif lokasyon sayisina
                # gore olceklenir: kucuk |N| -> kisa butce, buyuk |N| -> uzun.
                # Crossover gozlemi (bkz. rapor Bolum 5.2/5.3): |N| < ~20 icin
                # exact yontem zaten saniyeler icinde optimumu verir.
                # SAHA TEPKISELLIGI: canli CALCULATE/yeniden-rota her saha
                # etkilesiminde SENKRON calistigi icin butce kisa tutulur
                # (varsayilan 6 sn; Yonetici modunda 'Canli cozum suresi' ile
                # ayarlanabilir). Analiz sekmeleri (Sensitivity/Scalability) KENDI
                # ayri/uzun butcelerini kullanir; capstone sonuclari etkilenmez.
                gls_time_limit = max(2, min(int(live_budget), len(active_opt) // 4 + 2))

                # BACKFILL olcumu icin: yeniden optimizasyondan ONCEKI rotalarda
                # planli olan musteri kumesini yakala. Re-opt sonrasi yeni rotaya
                # giren (eski planda OLMAYAN) musteriler = bosalan zamana eklenen
                # "yeni isletme" sayisi. Bu, reddedilen dustukten sonra gercekten
                # backfill olup olmadigini OLCULEBILIR kilar.
                prev_routed = set()
                for _df_r in st.session_state.optimal_routes.values():
                    prev_routed.update(
                        _df_r[~_df_r["Mekan_Ismi"].str.startswith("🏠 ")]["Mekan_Ismi"]
                    )

                routes, dropped, solve_time, total_dist = run_optimization(
                    route_df       = route_df,
                    num_vehicles   = num_vehicles,
                    all_reps       = all_reps,
                    work_start_m   = work_start_m,
                    work_end_m     = work_end_m,
                    delta_min      = delta_min,
                    lambda_coef    = lambda_coef,
                    base_M         = 200_000,
                    time_limit     = gls_time_limit,
                    dist_matrix    = dist_matrix,
                    time_matrix    = time_matrix,
                    use_weighted_penalties = st.session_state.use_weighted_penalties,
                    status_col     = status_col,
                    visit_col      = visit_col,
                    veh_start_m    = veh_start_m,
                )

                # Dejenere "tum aktif dugumler dusuruldu" sonucunu (routes != None
                # ama hicbir musteri servis edilmemis) BASARISIZLIK gibi ele al:
                # tipik nedeni CANLI-origin saatinin mesai bitisini gecmesidir
                # (veh_start clamp -> work_end -> 0 kalan sure). Aksi halde DB'ye
                # zaten yazilmis ama ekranda plan bos kalir (sessiz tutarsizlik).
                served_total = 0
                if routes is not None:
                    for _df_r in routes.values():
                        served_total += len(
                            _df_r[~_df_r["Mekan_Ismi"].str.startswith("🏠 ")]
                        )

                if routes is not None and served_total > 0:
                    st.session_state.dropped_locations  = dropped
                    st.session_state.last_solve_time    = solve_time
                    st.session_state.last_total_dist_km = total_dist / 1000

                    assignment_dict  = {}
                    assigned_col_idx = df.columns.get_loc(assigned_col) + 1

                    for _, row in active_opt.iterrows():
                        match = df[df["Mekan_Ismi"] == row["Mekan_Ismi"]]
                        if not match.empty:
                            assignment_dict[match.index[0] + 2] = ""

                    for rep, df_r in routes.items():
                        for _, row in df_r.iterrows():
                            mekan = row["Mekan_Ismi"]
                            if not str(mekan).startswith("🏠 "):
                                match = df[df["Mekan_Ismi"] == mekan]
                                if not match.empty:
                                    assignment_dict[match.index[0] + 2] = rep

                    st.write("💾 Writing assignments to database...")
                    sheet_updates = [
                        {
                            "range":  gspread.utils.rowcol_to_a1(rno, assigned_col_idx),
                            "values": [[val]],
                        }
                        for rno, val in assignment_dict.items()
                    ]
                    if sheet_updates:
                        sheet_obj.batch_update(sheet_updates)

                    st.session_state.optimal_routes = routes
                    st.session_state.is_optimized   = True
                    st.session_state.update_data    = True

                    # BACKFILL olcumu: yeni rotada olup eski planda OLMAYAN musteriler.
                    new_routed = set()
                    for df_r in routes.values():
                        new_routed.update(
                            df_r[~df_r["Mekan_Ismi"].str.startswith("🏠 ")]["Mekan_Ismi"]
                        )
                    backfilled = new_routed - prev_routed
                    st.session_state.last_backfill_count = len(backfilled)

                    # Otomatik (saha geri bildirimi tetikli) yeniden optimizasyonda
                    # banner'i GERCEK backfill sonucuna gore guncelle (over-claim yok).
                    if _auto_calc:
                        nb = len(backfilled)
                        base_msg = st.session_state.reopt_message or "Rota CANLI konumdan yenilendi."
                        if nb > 0:
                            ornek = ", ".join(list(backfilled)[:3])
                            st.session_state.reopt_message = (
                                f"{base_msg} ✅ Bosalan zamana {nb} yeni isletme eklendi"
                                f" ({ornek}{'…' if nb > 3 else ''})."
                            )
                        else:
                            st.session_state.reopt_message = (
                                f"{base_msg} ℹ️ Kalan mesai yeni isletme eklemeye yetmedi"
                                f" (gunun ilerleyen saati)."
                            )

                    total = sum(
                        len(df_r[~df_r["Mekan_Ismi"].str.startswith("🏠 ")])
                        for df_r in routes.values()
                    )
                    bf_txt = (f" — +{len(backfilled)} backfill"
                              if _auto_calc and backfilled else "")
                    status_box.update(
                        label=(
                            f"✅ {total} locations assigned — "
                            f"{solve_time:.1f}s — "
                            f"{total_dist/1000:.1f} km total{bf_txt}"
                        ),
                        state="complete",
                        expanded=False,
                    )
                    st.rerun()
                else:
                    # Cozum bulunamadi (routes is None) VEYA dejenere all-dropped
                    # (routes != None ama served_total == 0). Her iki halde de ESKI
                    # plani KORURUZ (uzerine bos rota yazmayiz) ve operatoru NET
                    # uyaririz. empty_shift = dejenere durum (kalan mesai yetersiz).
                    empty_shift = routes is not None
                    status_box.update(
                        label=("⚠️ Re-opt bos plan uretti — kalan mesai yetersiz. "
                               "Onceki plan korunuyor."
                               if empty_shift else "⚠️ No solution found."),
                        state="error",
                    )
                    if _auto_calc:
                        # Bayat rotadan ziyaret/imzali noktalari ayikla; plani SIFIRLAMA.
                        if st.session_state.visited_today:
                            pruned = {}
                            for rep, df_r in st.session_state.optimal_routes.items():
                                pruned[rep] = df_r[
                                    ~df_r["Mekan_Ismi"].isin(st.session_state.visited_today)
                                ].reset_index(drop=True)
                            st.session_state.optimal_routes = pruned
                        st.session_state.reopt_message = (
                            "⛔ Yeniden optimizasyon BOS rota uretti (kalan mesai "
                            "yetersiz / saat mesai bitisini gecmis olabilir). DB durumu "
                            "guncellendi ANCAK onceki plan korundu. Calisma saatlerini "
                            "kontrol edip gerekirse manuel CALCULATE yapin."
                            if empty_shift else
                            "⚠️ Cozum bulunamadi — reddedilen/ziyaret edilen nokta rotadan "
                            "cikarildi. Parametreleri gozden gecirip manuel CALCULATE deneyin."
                        )
                        st.rerun()
                    elif empty_shift:
                        # Manuel CALCULATE ama hicbir lokasyon planlanamadi.
                        st.session_state.reopt_message = (
                            "⛔ Hicbir lokasyon planlanamadi: calisma saatleri / zaman "
                            "pencereleri mevcut isi karsilamiyor. Parametreleri gozden gecirin."
                        )
                        st.rerun()

    # ── TABS ──────────────────────────────────────────────────────────────────
    tab_map, tab_appt, tab_field, tab_sens, tab_scale = st.tabs([
        "🗺️ Map & Operations",
        "📅 Appointment Entry",
        "📱 Field Task Screen",
        "📊 Sensitivity Analysis",
        "⚡ Scalability Analysis",
    ])
    # Saha modunda analiz sekmelerini (Sensitivity / Scalability) GIZLE. Sekme
    # govdeleri DOM'da kalir ama saha temsilcisi goremez/tiklayamaz; Yonetici
    # modu acilinca geri gelir. (Capstone analiz araclari korunur.)
    if not admin_mode:
        st.markdown(
            "<style>div[data-baseweb='tab-list'] button:nth-child(4),"
            "div[data-baseweb='tab-list'] button:nth-child(5)"
            "{display:none !important;}</style>",
            unsafe_allow_html=True,
        )

    # ═════════════════════════════════════════════════════════════════════════
    # TAB 1 — MAP & OPERATIONS
    # ═════════════════════════════════════════════════════════════════════════
    with tab_map:
        selected_route_df = (
            st.session_state.optimal_routes.get(selected_rep, pd.DataFrame())
            if selected_rep else pd.DataFrame()
        )
        planned = (
            len(selected_route_df[~selected_route_df["Mekan_Ismi"].str.startswith("🏠 ")])
            if not selected_route_df.empty else 0
        )

        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        kpi1.metric("Total Locations", len(df))
        kpi2.metric("Active Tasks",    len(active_df))
        kpi3.metric("Planned Visits",  planned)
        kpi4.metric(
            "Sacrificed (Dropped)",
            len(st.session_state.dropped_locations),
            delta_color="inverse",
        )

        # Solution metrics row
        if st.session_state.last_solve_time is not None:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("⏱️ Solve Time", f"{st.session_state.last_solve_time:.2f}s")
            m2.metric("📏 Total Distance", f"{st.session_state.last_total_dist_km:.1f} km")
            penalty_mode = "Weighted (WPC)" if st.session_state.use_weighted_penalties else "Uniform (M=200k)"
            m3.metric("🏆 Penalty Mode", penalty_mode)
            # Son saha-geri-bildirimi tetikli yeniden optimizasyonda bosalan zamana
            # eklenen yeni isletme sayisi (backfill) — kullaniciya GORUNUR.
            bf = st.session_state.last_backfill_count
            m4.metric("🔄 Son Backfill", "—" if bf is None else f"+{bf} işletme")

        col_map, col_ops = st.columns([2.5, 1])

        with col_map:
            m_lat = df["Lat"].mean() if not df.empty else 39.9334
            m_lon = df["Lon"].mean() if not df.empty else 32.8597
            fmap  = folium.Map(location=[m_lat, m_lon], zoom_start=12, tiles="CartoDB positron")

            # Her satıcının BAŞLANGIÇ noktasını haritada göster. Saha geri
            # bildiriminden (SIGNED/WARM/REJECTED) sonra bu nokta sabah deposu
            # DEĞİL, satıcının CANLI konumudur (en son işlem yaptığı işletme) —
            # yeni rota da bu noktadan başlar. Harita bunu net biçimde
            # "📍 ŞU AN BURADA" olarak gösterir; böylece reddedilen işletme,
            # rotanın görünür başlangıç noktası olur.
            for rep in st.session_state.rep_depots:
                live = st.session_state.rep_live_origin.get(rep)
                if live:
                    folium.Marker(
                        [live["lat"], live["lon"]],
                        popup=f"📍 {rep} — ŞU AN BURADA ({live.get('address', '')})",
                        tooltip=f"📍 {rep} şu an burada — rota buradan başlıyor",
                        icon=folium.Icon(color="blue", icon="user", prefix="fa"),
                    ).add_to(fmap)
                else:
                    dep = st.session_state.rep_depots[rep]
                    folium.Marker(
                        [dep["lat"], dep["lon"]],
                        popup=f"🏠 {rep} başlangıç",
                        icon=folium.Icon(color="black", icon="home", prefix="fa"),
                    ).add_to(fmap)

            today       = date.today().isoformat()
            today_appts = {
                v["location"]: v["time"]
                for v in st.session_state.appointments.values()
                if v.get("rep") == selected_rep and v.get("date") == today
            }

            for _, row in df.iterrows():
                d_val = str(row[status_col]).upper()
                color = (
                    "green"  if "IMZAL"   in d_val else
                    "orange" if "SICAK"   in d_val else
                    "red"    if "OLUMSUZ" in d_val else
                    "blue"
                )
                if row["Mekan_Ismi"] in st.session_state.dropped_locations:
                    color = "lightgray"

                popup_text = row["Mekan_Ismi"]
                assigned   = str(row.get(assigned_col, "")).strip()
                if assigned and assigned.lower() != "nan" and assigned != "":
                    popup_text += f" → {assigned}"
                if row["Mekan_Ismi"] in today_appts:
                    popup_text += f" ⏰ {today_appts[row['Mekan_Ismi']]}"

                folium.Marker(
                    [row["Lat"], row["Lon"]],
                    popup=popup_text,
                    icon=folium.Icon(color=color),
                ).add_to(fmap)

            if st.session_state.is_optimized and not selected_route_df.empty:
                points = [[r["Lat"], r["Lon"]] for _, r in selected_route_df.iterrows()]
                if len(points) > 1:
                    folium.PolyLine(points, color="#3498DB", weight=5, opacity=0.8).add_to(fmap)
                order = 1
                for _, row in selected_route_df.iterrows():
                    if not str(row["Mekan_Ismi"]).startswith("🏠 "):
                        folium.Marker(
                            [row["Lat"], row["Lon"]],
                            popup=row["Mekan_Ismi"],
                            icon=folium.DivIcon(
                                html=(
                                    f'<div style="font-family:sans-serif;color:white;'
                                    f"font-weight:bold;background:rgba(0,0,0,0.8);"
                                    f"border-radius:50%;width:28px;height:28px;"
                                    f"display:flex;align-items:center;"
                                    f'justify-content:center;border:2px solid white;">'
                                    f"{order}</div>"
                                ),
                                icon_size=(28, 28),
                                icon_anchor=(14, 14),
                            ),
                        ).add_to(fmap)
                        order += 1

            st_folium(fmap, width="100%", height=600, key="main_map")

        with col_ops:
            st.subheader("⚡ Operations Center")
            search   = st.text_input("🔍 Search Location:", placeholder="Type name...")
            loc_list = list(df["Mekan_Ismi"].unique())
            if search:
                loc_list = [x for x in loc_list if search.lower() in x.lower()]

            target = (
                st.selectbox("Select Location:", loc_list)
                if loc_list
                else (st.warning("No results.") or None)
            )

            if target:
                target_row = df[df["Mekan_Ismi"] == target]
                if not target_row.empty:
                    row_idx = target_row.index[0] + 2
                    with st.container(border=True):
                        st.markdown(f"**{target}**")

                        assigned_val = str(target_row[assigned_col].values[0]).strip()
                        if assigned_val and assigned_val.lower() != "nan" and assigned_val != "":
                            st.caption(f"Assigned Rep: **{assigned_val}**")
                        else:
                            st.caption("Not assigned yet")

                        current_appt = df[df["Mekan_Ismi"] == target][rand_col].values[0]
                        st.caption(
                            "Scheduled Appointment: "
                            + (
                                str(current_appt)
                                if pd.notna(current_appt) and str(current_appt).strip() != ""
                                else "None"
                            )
                        )

                        if selected_rep:
                            today_appt_key = f"{selected_rep}_{target}_{date.today().isoformat()}"
                            if today_appt_key in st.session_state.appointments:
                                st.info(f"📅 Appointment today: {st.session_state.appointments[today_appt_key]['time']}")

                        c1, c2 = st.columns([2, 1])
                        new_time = c1.text_input(
                            "Time:", placeholder="14:30",
                            label_visibility="collapsed", key=f"t_{target}"
                        )
                        if c2.button("💾", help="Save", use_container_width=True):
                            if is_valid_time_format(new_time):
                                sheet_obj.update_cell(
                                    row_idx, df.columns.get_loc(rand_col) + 1, new_time
                                )
                                st.session_state.update_data = True
                                st.rerun()
                            else:
                                st.error("Format: HH:MM")

                    # Saha geri bildirimi -> CRM guncelleme -> otomatik yeniden optimizasyon
                    # (closed-loop outcome-driven re-optimization). Eger rota daha once
                    # olusturulduysa, durum degisikligi ANINDA yeni rota tetikler.
                    _was_optimized = st.session_state.is_optimized

                    if st.button("✅ SIGNED", use_container_width=True, type="secondary", key="foc_signed"):
                        v_val = df[df["Mekan_Ismi"] == target][visit_col].values[0]
                        sheet_obj.update_cell(row_idx, 6, "IMZALANDI")
                        sheet_obj.update_cell(
                            row_idx, df.columns.get_loc(visit_col) + 1,
                            1 if pd.isna(v_val) or v_val == "" else int(v_val) + 1,
                        )
                        st.session_state.update_data = True
                        if _was_optimized:
                            record_live_origin(target)   # canli konum/saat origin
                            st.session_state.auto_reoptimize = True
                            st.session_state.reopt_message = (
                                f"✅ {target} imzalandi -> rota CANLI konumdan "
                                f"yeniden hesaplandi."
                            )
                        st.balloons()
                        st.rerun()

                    cb1, cb2 = st.columns(2)
                    if cb1.button("🔥 WARM", use_container_width=True, key="foc_warm"):
                        v_val = df[df["Mekan_Ismi"] == target][visit_col].values[0]
                        sheet_obj.update_cell(row_idx, 6, "SICAK")
                        sheet_obj.update_cell(
                            row_idx, df.columns.get_loc(visit_col) + 1,
                            1 if pd.isna(v_val) or v_val == "" else int(v_val) + 1,
                        )
                        st.session_state.update_data = True
                        if _was_optimized:
                            record_live_origin(target)   # canli konum/saat origin
                            st.session_state.auto_reoptimize = True
                            st.session_state.reopt_message = (
                                f"🔥 {target} sicak -> oncelik guncellendi, rota "
                                f"CANLI konumdan yenilendi."
                            )
                        st.rerun()
                    if cb2.button("❌ REJECTED", use_container_width=True, key="foc_rejected"):
                        # Kapidan ret: ziyaret sayisini artir + durumu OLUMSUZ yap.
                        # 3+ ziyaret olursa churn kurali devreye girer ve mekan
                        # havuzdan cikar. Bosalan zamana yeni musteri eklenip
                        # eklenmedigi (backfill) yeniden optimizasyon SONRASI
                        # gercek sonuca gore raporlanir (tetik blogu).
                        v_val = df[df["Mekan_Ismi"] == target][visit_col].values[0]
                        new_visits = 1 if pd.isna(v_val) or v_val == "" else int(v_val) + 1
                        sheet_obj.update_cell(row_idx, 6, "OLUMSUZ")
                        sheet_obj.update_cell(
                            row_idx, df.columns.get_loc(visit_col) + 1, new_visits
                        )
                        # Reddedilen isletme artik hicbir saticiya atanmis olmamali:
                        # bayat Atanan_Satisci hucresini temizle.
                        sheet_obj.update_cell(
                            row_idx, df.columns.get_loc(assigned_col) + 1, ""
                        )
                        st.session_state.update_data = True
                        if _was_optimized:
                            record_live_origin(target)   # canli konum/saat origin
                            st.session_state.auto_reoptimize = True
                            churn = " (3+ ziyaret: havuzdan cikarildi)" if new_visits >= 3 else ""
                            # Over-claim yok: backfill sonucu tetik blogunda eklenecek.
                            st.session_state.reopt_message = (
                                f"❌ {target} ret{churn} -> rota CANLI konumdan yeniden "
                                f"hesaplaniyor."
                            )
                        st.rerun()

        # Full Team Summary Panel
        if st.session_state.is_optimized and st.session_state.optimal_routes:
            st.markdown("---")
            st.subheader("📊 Full Team Summary Panel")
            summary_cols = st.columns(len(st.session_state.optimal_routes))
            for i, (s, df_r) in enumerate(st.session_state.optimal_routes.items()):
                visit_count = len(df_r[~df_r["Mekan_Ismi"].str.startswith("🏠 ")])
                summary_cols[i].metric(
                    label=s,
                    value=f"{visit_count} visits",
                    delta="selected ✓" if s == selected_rep else None,
                )

        if st.session_state.dropped_locations:
            st.error(
                "🚨 **Unreachable Locations:** "
                + ", ".join(st.session_state.dropped_locations)
            )

    # ═════════════════════════════════════════════════════════════════════════
    # TAB 2 — APPOINTMENT ENTRY
    # ═════════════════════════════════════════════════════════════════════════
    with tab_appt:
        st.subheader("📅 Appointment Management")
        col_form, col_list = st.columns([1, 1.5])

        rep_options = (
            st.session_state.sales_reps_list
            or ["— Add a team member first —"]
        )

        with col_form:
            st.markdown("#### ➕ Add New Appointment")
            with st.container(border=True):
                appt_rep = st.selectbox("Representative:", rep_options, key="appt_rep")
                appt_loc_list = list(df["Mekan_Ismi"].unique())
                appt_search = st.text_input(
                    "🔍 Search Location:", placeholder="Type location name...", key="appt_search"
                )
                if appt_search:
                    appt_loc_list = [
                        x for x in appt_loc_list if appt_search.lower() in x.lower()
                    ]

                if appt_loc_list:
                    appt_loc = st.selectbox("Location:", appt_loc_list, key="appt_loc")
                else:
                    st.warning("No matching location.")
                    appt_loc = None

                appt_date = st.date_input(
                    "Date:", value=date.today(), min_value=date.today(), key="appt_date"
                )
                appt_time = st.text_input("Time:", placeholder="09:30", key="appt_time")
                appt_note = st.text_input(
                    "Note (optional):", placeholder="Meeting topic...", key="appt_note"
                )

                if st.button("📌 Add Appointment", type="primary", use_container_width=True):
                    if not appt_loc:
                        st.error("Select a location.")
                    elif not is_valid_time_format(appt_time):
                        st.error("Time format: HH:MM")
                    elif appt_rep == "— Add a team member first —":
                        st.error("Select a valid representative.")
                    else:
                        appt_key = f"{appt_rep}_{appt_loc}_{appt_date.isoformat()}"
                        st.session_state.appointments[appt_key] = {
                            "rep":      appt_rep,
                            "location": appt_loc,
                            "date":     appt_date.isoformat(),
                            "time":     appt_time,
                            "note":     appt_note,
                        }
                        st.success(f"✅ {appt_loc} added!")
                        st.rerun()

        with col_list:
            st.markdown(f"#### 📋 {selected_rep or 'Entire Team'} — Appointments")
            rep_appts = sorted(
                [
                    v for v in st.session_state.appointments.values()
                    if not selected_rep or v.get("rep") == selected_rep
                ],
                key=lambda x: (x["date"], x["time"]),
            )

            if not rep_appts:
                st.info("No appointments.")
            else:
                today = date.today().isoformat()
                for appt in rep_appts:
                    with st.container(border=True):
                        col_a, col_b = st.columns([4, 1])
                        with col_a:
                            date_display = (
                                "🟢 **Today**"
                                if appt["date"] == today
                                else f"📅 {date.fromisoformat(appt['date']).strftime('%d.%m.%Y')}"
                            )
                            st.markdown(
                                f"{date_display} — **{appt['location']}** "
                                f"*({appt['rep']})*"
                            )
                            st.caption(
                                f"⏰ {appt['time']}"
                                + (f" | 📝 {appt['note']}" if appt.get("note") else "")
                            )
                        with col_b:
                            del_key = f"{appt['rep']}_{appt['location']}_{appt['date']}"
                            if st.button("🗑️", key=f"del_{del_key}", help="Delete"):
                                del st.session_state.appointments[del_key]
                                st.rerun()

    # ═════════════════════════════════════════════════════════════════════════
    # TAB 3 — FIELD TASK SCREEN
    # ═════════════════════════════════════════════════════════════════════════
    with tab_field:
        st.subheader("📱 Mobile Field Task List")

        selected_route_df = (
            st.session_state.optimal_routes.get(selected_rep, pd.DataFrame())
            if selected_rep else pd.DataFrame()
        )

        if selected_route_df.empty:
            st.info("👆 Please calculate assignments from the Map tab first.")
        else:
            st.markdown(
                "> 💡 **Note for Field Team:** Press **'Start'** when you arrive, "
                "and **'Finish'** when leaving."
            )
            order_no = 1
            for _, row in selected_route_df.iterrows():
                if str(row["Mekan_Ismi"]).startswith("🏠 "):
                    continue

                mekan = row["Mekan_Ismi"]
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 1, 1])

                    with c1:
                        st.markdown(f"#### {order_no}. {mekan}")
                        st.caption(f"Status: {row[status_col]}")

                    with c2:
                        if st.button("▶️ Start", key=f"start_{mekan}", use_container_width=True):
                            st.session_state[f"time_start_{mekan}"] = pd.Timestamp.now()
                            st.toast(f"{mekan} meeting started!")

                    with c3:
                        if st.button("⏹️ Finish", key=f"end_{mekan}", use_container_width=True):
                            if f"time_start_{mekan}" in st.session_state:
                                diff_sec = int((
                                    pd.Timestamp.now()
                                    - st.session_state[f"time_start_{mekan}"]
                                ).total_seconds())   # .seconds gun-ici kalintiyi verir (24s+ hatali)
                                diff_min = diff_sec // 60
                                st.success(
                                    f"Meeting lasted "
                                    f"{'%d minutes' % diff_min if diff_min else '%d seconds' % diff_sec}."
                                )
                            else:
                                st.error("You must press Start first!")
                    order_no += 1

    # ═════════════════════════════════════════════════════════════════════════
    # TAB 4 — SENSITIVITY ANALYSIS  (5.2.1)
    # ═════════════════════════════════════════════════════════════════════════
    with tab_sens:
        st.subheader("📊 Sensitivity Analysis")
        st.markdown(
            "Systematically vary a model parameter and observe its effect on "
            "solution cost, dropped nodes, and solve time. "
            "Requires a depot location and at least one team member."
        )

        sa_reps_ready = [r for r in st.session_state.sales_reps_list if r in st.session_state.rep_depots]
        if not sa_reps_ready:
            st.warning("⚠️ Önce sidebar'dan satıcı ekle ve başlangıç noktası gir.")
        elif active_df.empty:
            st.warning("⚠️ Sheets'te aktif lokasyon bulunamadı.")
        else:
            all_reps_sa     = sa_reps_ready
            num_vehicles_sa = len(all_reps_sa)

            sa_col1, sa_col2 = st.columns([1, 2])
            with sa_col1:
                param_choice = st.selectbox(
                    "Parameter to sweep:",
                    ["δ — Appointment slack (min)",
                     "λ — Load-balance coefficient",
                     "Working-hour duration (hours)",
                     "Disjunction penalty M"],
                )
                sa_time_limit = st.number_input(
                    "Solver time limit per run (s)", min_value=5, max_value=60, value=10
                )

                if param_choice == "δ — Appointment slack (min)":
                    sweep_values   = [10, 20, 30, 45, 60]
                    sweep_label    = "δ (min)"
                elif param_choice == "λ — Load-balance coefficient":
                    sweep_values   = [0, 50, 100, 200, 500]
                    sweep_label    = "λ"
                elif param_choice == "Working-hour duration (hours)":
                    sweep_values   = [6, 7, 8, 9, 10]
                    sweep_label    = "Duration (h)"
                else:
                    sweep_values   = [100_000, 1_000_000, 5_000_000, 10_000_000, 50_000_000]
                    sweep_label    = "M (penalty)"

                run_sa = st.button("▶️ Run Sensitivity Analysis", type="primary", use_container_width=True)

            with sa_col2:
                st.info(
                    f"Will run **{len(sweep_values)} experiments** "
                    f"with ≤{sa_time_limit}s per run — "
                    f"estimated max wait: **{len(sweep_values) * sa_time_limit}s**."
                )

            if run_sa:
                sa_active = active_df.copy()
                sa_active["_mandatory_rep"] = ""
                depot_rows_sa = [
                    {"Mekan_Ismi": f"🏠 {r}", "Lat": st.session_state.rep_depots[r]["lat"],
                     "Lon": st.session_state.rep_depots[r]["lon"], rand_col: f"{work_start:02d}:00",
                     status_col: "", visit_col: 0, "_mandatory_rep": ""}
                    for r in all_reps_sa
                ]
                route_df_sa = pd.concat([pd.DataFrame(depot_rows_sa), sa_active], ignore_index=True)

                records = []
                progress_bar = st.progress(0, text="Running experiments...")

                for k, val in enumerate(sweep_values):
                    # Resolve parameter for this run
                    if param_choice == "δ — Appointment slack (min)":
                        run_delta, run_lambda, run_M = val, lambda_coef, 10_000_000
                        run_ws, run_we = work_start_m, work_end_m
                    elif param_choice == "λ — Load-balance coefficient":
                        run_delta, run_lambda, run_M = delta_min, val, 10_000_000
                        run_ws, run_we = work_start_m, work_end_m
                    elif param_choice == "Working-hour duration (hours)":
                        run_delta, run_lambda, run_M = delta_min, lambda_coef, 10_000_000
                        run_ws  = work_start_m
                        run_we  = work_start_m + val * 60
                    else:
                        run_delta, run_lambda, run_M = delta_min, lambda_coef, val
                        run_ws, run_we = work_start_m, work_end_m

                    rts, drp, st_sec, td = run_optimization(
                        route_df     = route_df_sa,
                        num_vehicles = num_vehicles_sa,
                        all_reps     = all_reps_sa,
                        work_start_m = run_ws,
                        work_end_m   = run_we,
                        delta_min    = run_delta,
                        lambda_coef  = run_lambda,
                        base_M       = run_M,
                        time_limit   = sa_time_limit,
                        use_weighted_penalties = st.session_state.use_weighted_penalties,
                        status_col   = status_col,
                        visit_col    = visit_col,
                    )

                    visited = (
                        sum(
                            len(r[~r["Mekan_Ismi"].str.startswith("🏠 ")])
                            for r in rts.values()
                        )
                        if rts else 0
                    )
                    records.append({
                        sweep_label:         val,
                        "Visited":           visited,
                        "Dropped":           len(drp),
                        "Total dist (km)":   round(td / 1000, 2) if td else 0,
                        "Solve time (s)":    round(st_sec, 2),
                        "Feasible":          "✅" if rts else "❌",
                    })
                    progress_bar.progress((k + 1) / len(sweep_values),
                                          text=f"Experiment {k+1}/{len(sweep_values)} done")

                results_df = pd.DataFrame(records)
                st.session_state.sensitivity_results = results_df
                progress_bar.empty()

            if st.session_state.sensitivity_results is not None:
                res = st.session_state.sensitivity_results
                st.markdown("#### Results Table")
                st.dataframe(res, use_container_width=True)

                if PLOTLY_AVAILABLE and not res.empty:
                    x_col = res.columns[0]
                    st.markdown("#### Performance Profiles")
                    c_v, c_d = st.columns(2)
                    with c_v:
                        fig = px.bar(
                            res, x=x_col, y="Visited",
                            title="Visited locations",
                            labels={"Visited": "# Visited"},
                            color_discrete_sequence=["#2ECC71"],
                        )
                        st.plotly_chart(fig, use_container_width=True)
                    with c_d:
                        fig2 = px.bar(
                            res, x=x_col, y="Dropped",
                            title="Dropped locations",
                            labels={"Dropped": "# Dropped"},
                            color_discrete_sequence=["#E74C3C"],
                        )
                        st.plotly_chart(fig2, use_container_width=True)

                    c_dist, c_time = st.columns(2)
                    with c_dist:
                        fig3 = px.line(
                            res, x=x_col, y="Total dist (km)",
                            title="Total route distance",
                            markers=True,
                        )
                        st.plotly_chart(fig3, use_container_width=True)
                    with c_time:
                        fig4 = px.line(
                            res, x=x_col, y="Solve time (s)",
                            title="Solver computation time",
                            markers=True,
                            color_discrete_sequence=["#9B59B6"],
                        )
                        st.plotly_chart(fig4, use_container_width=True)
                elif not PLOTLY_AVAILABLE:
                    st.info("Install plotly (`pip install plotly`) for charts.")

    # ═════════════════════════════════════════════════════════════════════════
    # TAB 5 — SCALABILITY ANALYSIS  (5.2.4)
    # ═════════════════════════════════════════════════════════════════════════
    with tab_scale:
        st.subheader("⚡ Computational Scalability Analysis")
        st.markdown(
            "Benchmark solution quality and solve time as functions of "
            "instance size |N| and number of vehicles K. "
            "Uses a random subsample of active locations for each experiment."
        )

        sc_reps_ready = [r for r in st.session_state.sales_reps_list if r in st.session_state.rep_depots]
        if not sc_reps_ready:
            st.warning("⚠️ Önce sidebar'dan satıcı ekle ve başlangıç noktası gir.")
        elif len(active_df) < 5:
            st.warning("⚠️ Need at least 5 active locations for scalability testing.")
        else:
            sc_col1, sc_col2 = st.columns([1, 2])
            with sc_col1:
                scale_mode = st.selectbox(
                    "Sweep over:",
                    ["Instance size |N|", "Number of vehicles K"],
                )
                sc_time_limit = st.number_input(
                    "Solver time limit per run (s)", min_value=5, max_value=60,
                    value=10, key="sc_tl"
                )
                n_total = len(active_df)

                if scale_mode == "Instance size |N|":
                    # 5 evenly spaced sizes from 20% to 100%
                    fractions  = [0.2, 0.4, 0.6, 0.8, 1.0]
                    sizes      = [max(5, int(n_total * f)) for f in fractions]
                    sizes      = sorted(set(sizes))
                    k_fixed    = len(st.session_state.sales_reps_list)
                    st.caption(f"K fixed at {k_fixed} vehicles. |N| will vary: {sizes}")
                else:
                    n_fixed    = n_total
                    max_k      = min(len(st.session_state.sales_reps_list), 6)
                    k_values   = list(range(1, max_k + 1))
                    st.caption(f"|N| fixed at {n_fixed}. K will vary: {k_values}")

                run_scale = st.button("▶️ Run Scalability Analysis", type="primary", use_container_width=True)

            with sc_col2:
                if scale_mode == "Instance size |N|":
                    n_runs = len(sizes)
                else:
                    n_runs = len(k_values)
                st.info(
                    f"Will run **{n_runs} experiments** "
                    f"with ≤{sc_time_limit}s per run — "
                    f"estimated max wait: **{n_runs * sc_time_limit}s**."
                )

            if run_scale:
                records_sc = []
                progress_sc = st.progress(0, text="Running scalability experiments...")

                all_reps_sc = sc_reps_ready

                def _build_route_df(sub_active, reps_for_run):
                    sub = sub_active.copy()
                    sub["_mandatory_rep"] = ""
                    depot_rows_sc = [
                        {"Mekan_Ismi": f"🏠 {r}", "Lat": st.session_state.rep_depots[r]["lat"],
                         "Lon": st.session_state.rep_depots[r]["lon"], rand_col: f"{work_start:02d}:00",
                         status_col: "", visit_col: 0, "_mandatory_rep": ""}
                        for r in reps_for_run
                    ]
                    return pd.concat([pd.DataFrame(depot_rows_sc), sub], ignore_index=True)

                if scale_mode == "Instance size |N|":
                    experiments = [(sz, k_fixed) for sz in sizes]
                else:
                    experiments = [(n_fixed, k) for k in k_values]

                for idx_e, (n_exp, k_exp) in enumerate(experiments):
                    sub_active = active_df.sample(
                        n=min(n_exp, len(active_df)), random_state=42
                    ).reset_index(drop=True)
                    # Pad rep list if K > available reps
                    reps_sc = all_reps_sc[:k_exp]
                    while len(reps_sc) < k_exp:
                        # Placeholder reps use first rep's depot
                        placeholder = f"Rep_{len(reps_sc)+1}"
                        st.session_state.rep_depots[placeholder] = st.session_state.rep_depots[all_reps_sc[0]]
                        reps_sc = reps_sc + [placeholder]
                    route_df_sc = _build_route_df(sub_active, reps_sc)

                    rts_sc, drp_sc, st_sec_sc, td_sc = run_optimization(
                        route_df     = route_df_sc,
                        num_vehicles = k_exp,
                        all_reps     = reps_sc,
                        work_start_m = work_start_m,
                        work_end_m   = work_end_m,
                        delta_min    = delta_min,
                        lambda_coef  = lambda_coef,
                        base_M       = 10_000_000,
                        time_limit   = sc_time_limit,
                        use_weighted_penalties = st.session_state.use_weighted_penalties,
                        status_col   = status_col,
                        visit_col    = visit_col,
                    )

                    visited_sc = (
                        sum(
                            len(r[~r["Mekan_Ismi"].str.startswith("🏠 ")])
                            for r in rts_sc.values()
                        )
                        if rts_sc else 0
                    )
                    records_sc.append({
                        "|N| nodes":          n_exp,
                        "K vehicles":         k_exp,
                        "Visited":            visited_sc,
                        "Dropped":            len(drp_sc),
                        "Total dist (km)":    round(td_sc / 1000, 2) if td_sc else 0,
                        "Solve time (s)":     round(st_sec_sc, 2),
                        "Feasible":           "✅" if rts_sc else "❌",
                    })
                    progress_sc.progress(
                        (idx_e + 1) / len(experiments),
                        text=f"Experiment {idx_e+1}/{len(experiments)} — |N|={n_exp}, K={k_exp}"
                    )

                st.session_state.scalability_results = pd.DataFrame(records_sc)
                progress_sc.empty()

            if st.session_state.scalability_results is not None:
                sc_res = st.session_state.scalability_results
                st.markdown("#### Results Table")
                st.dataframe(sc_res, use_container_width=True)

                if PLOTLY_AVAILABLE and not sc_res.empty:
                    x_sc = "|N| nodes" if scale_mode == "Instance size |N|" else "K vehicles"
                    st.markdown("#### Scalability Profiles")
                    c_st, c_dr = st.columns(2)
                    with c_st:
                        fig_st = px.line(
                            sc_res, x=x_sc, y="Solve time (s)",
                            title="Solve time vs. instance size",
                            markers=True,
                            color_discrete_sequence=["#E67E22"],
                        )
                        st.plotly_chart(fig_st, use_container_width=True)
                    with c_dr:
                        fig_dr = px.bar(
                            sc_res, x=x_sc, y=["Visited", "Dropped"],
                            title="Visit coverage vs. instance size",
                            barmode="stack",
                        )
                        st.plotly_chart(fig_dr, use_container_width=True)
                elif not PLOTLY_AVAILABLE:
                    st.info("Install plotly (`pip install plotly`) for charts.")

except Exception as e:
    # Saha temsilcisine teknik traceback GOSTERME (korkutucu + bilgi sizdirir).
    # Ham hata ayrintisi yalnizca Yonetici modunda gosterilir.
    st.error("⚠️ Beklenmeyen bir hata oluştu. Lütfen sayfayı yenileyin; "
             "sorun sürerse yöneticinize bildirin.")
    if st.session_state.get("admin_mode", False):
        st.exception(e)
