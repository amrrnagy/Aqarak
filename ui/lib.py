"""Shared Streamlit pieces: language, styling, header, listing cards."""
from __future__ import annotations

import html
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio
import streamlit as st
from streamlit import config as st_config

import logic

T = {
 "en": dict(hero="Find your next home in Egypt", hero_sub="Search listings, compare prices and plan your instalments.", home="Home", browse="Browse", listing="Listing", compare="Compare", insights="Market insights",
  chat="Chat", search_ph="Search area, city, developer…", search="Search", kpi_listings="Listings",
  kpi_ppsqm="Median price / sqm", kpi_cities="Cities", featured="Featured listings", top_areas="Top neighborhoods (median price / sqm)",
  top_devs="Top developers (by listings)", city="City", area="Neighborhood", type="Type", price="Price (EGP)",
  size="Size (sqm)", beds="Bedrooms", baths="Bathrooms", completion="Completion", all="All", any="Any", sort="Sort by",
  s_price_asc="Price: low to high", s_price_desc="Price: high to low", s_ppsqm="Price per sqm", s_new="Newest",
  view="View", add_cmp="Compare", in_cmp="Added", demo="Demo data", no_results="No listings match these filters.",
  page="Page", results="results", incl_demo="Include demo listings", ppsqm="Price / sqm", developer="Developer",
  down="Down payment", date="Listing date", as_of="Listing as of", bayut="View photos on Bayut", source="Source: Bayut (scraped Nov 2025–Mar 2026). Check the original listing for current price.",
  demo_warn="This is a synthetic demo listing, not a real offer.", similar="Similar listings", calc_inst="Instalment calculator",
  down_pct="Down payment %", years="Years", rate="Annual rate % (0 = interest-free)", monthly="Monthly payment",
  calc_roi="ROI estimate", rent="Monthly rent (EGP)", apprec="Yearly appreciation %", horizon="Horizon (years)",
  gross_yield="Gross yield %", future_value="Estimated value", total_gain="Total gain", total_ret="Total return %",
  scenario="Scenario calculator: results follow only from the numbers you enter, not a quote or a forecast.",
  rent_hint="Starting rent = median real monthly rent for this neighborhood and bedroom count.",
  pick="Pick 2 to 4 listings", cmp_empty="Add listings from Browse, or pick them here.", rent_vs_price="Rent vs. price by neighborhood",
  yield_note="Indicative gross yield = median monthly rent × 12 ÷ median sale price (real data only).",
  dev_score="Developer scorecard (real data)", dev_fin="Developer financials", demo_fin="Demo data: synthetic figures, not real company results.",
  ask="Ask about listings, installments or ROI…", chat_err="Could not reach the assistant", no_data="No data found. Run the data scripts first (see the project summary).",
  select_first="Choose a listing from Browse first.", listings_n="listings", median="Median", count="Listings",
  map_title="Neighborhood map", map_hint="Bubble size = number of listings, color = median price per sqm. Click a bubble to filter the list.",
  map_nocoords="neighborhoods have no coordinates and are not shown.", map_clear="Clear map selection", map_on="Showing only",
  smart="Smart search (AI)", smart_help="Finds listings by meaning, in Arabic or English.", s_relevance="Best match",
  smart_missing="Smart search needs: pip install sentence-transformers. Using plain text search.", smart_loading="Preparing smart search (first time only)…"),
 "ar": dict(hero="اعثر على بيتك القادم في مصر", hero_sub="ابحث في العقارات وقارن الأسعار وخطط لأقساطك.", home="الرئيسية", browse="تصفح", listing="العقار", compare="مقارنة", insights="تحليلات السوق",
  chat="المساعد", search_ph="ابحث عن منطقة، مدينة، مطوّر…", search="بحث", kpi_listings="عدد العقارات",
  kpi_ppsqm="متوسط سعر المتر", kpi_cities="المدن", featured="عقارات مميزة", top_areas="أهم المناطق (وسيط سعر المتر)",
  top_devs="أهم المطورين (حسب عدد العقارات)", city="المدينة", area="المنطقة", type="النوع", price="السعر (جنيه)",
  size="المساحة (م²)", beds="غرف النوم", baths="الحمامات", completion="حالة الإنجاز", all="الكل", any="أي", sort="ترتيب حسب",
  s_price_asc="السعر: الأقل أولاً", s_price_desc="السعر: الأعلى أولاً", s_ppsqm="سعر المتر", s_new="الأحدث",
  view="عرض", add_cmp="قارن", in_cmp="تمت الإضافة", demo="بيانات تجريبية", no_results="لا توجد عقارات مطابقة.",
  page="صفحة", results="نتيجة", incl_demo="إظهار العقارات التجريبية", ppsqm="سعر المتر", developer="المطوّر",
  down="المقدّم", date="تاريخ الإعلان", as_of="الإعلان بتاريخ", bayut="عرض الصور على بيوت", source="المصدر: بيوت (بيانات من نوفمبر 2025 إلى مارس 2026). راجع الإعلان الأصلي للسعر الحالي.",
  demo_warn="هذا عقار تجريبي افتراضي وليس عرضاً حقيقياً.", similar="عقارات مشابهة", calc_inst="حاسبة الأقساط",
  down_pct="نسبة المقدّم %", years="عدد السنوات", rate="الفائدة السنوية % (0 = بدون فائدة)", monthly="القسط الشهري",
  calc_roi="تقدير العائد", rent="الإيجار الشهري (جنيه)", apprec="الزيادة السنوية في السعر %", horizon="المدة (سنوات)",
  gross_yield="العائد الإجمالي %", future_value="القيمة المقدّرة", total_gain="إجمالي الربح", total_ret="إجمالي العائد %",
  scenario="حاسبة سيناريوهات: النتائج تعتمد فقط على الأرقام التي تدخلها، وليست عرض سعر ولا توقعاً.",
  rent_hint="الإيجار المبدئي = وسيط الإيجار الحقيقي لنفس المنطقة وعدد الغرف.",
  pick="اختر من 2 إلى 4 عقارات", cmp_empty="أضف عقارات من صفحة التصفح أو اخترها هنا.", rent_vs_price="الإيجار مقابل السعر حسب المنطقة",
  yield_note="العائد الإجمالي التقريبي = وسيط الإيجار الشهري × 12 ÷ وسيط سعر البيع (بيانات حقيقية فقط).",
  dev_score="بطاقة أداء المطورين (بيانات حقيقية)", dev_fin="الماليات (بيانات المطورين)", demo_fin="بيانات تجريبية: أرقام افتراضية وليست نتائج حقيقية للشركات.",
  ask="اسأل عن العقارات أو الأقساط أو العائد…", chat_err="تعذر الاتصال بالمساعد", no_data="لا توجد بيانات. شغّل سكربتات البيانات أولاً.",
  select_first="اختر عقاراً من صفحة التصفح أولاً.", listings_n="عقار", median="الوسيط", count="عدد العقارات",
  map_title="خريطة المناطق", map_hint="حجم الدائرة = عدد العقارات، اللون = وسيط سعر المتر. اضغط على دائرة لتصفية القائمة.",
  map_nocoords="مناطق بلا إحداثيات ولا تظهر على الخريطة.", map_clear="مسح اختيار الخريطة", map_on="عرض فقط",
  smart="بحث ذكي (AI)", smart_help="يبحث بالمعنى بالعربية أو الإنجليزية.", s_relevance="الأنسب",
  smart_missing="البحث الذكي يحتاج: pip install sentence-transformers. تم استخدام البحث النصي العادي.", smart_loading="جارٍ تجهيز البحث الذكي (أول مرة فقط)…"),
}

BASE = """
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap');
html, body, .stApp, .stApp button, .stApp input, .stApp textarea { font-family: 'Cairo', sans-serif; }
.stApp { background: var(--bg); color: var(--fg); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"] { display: none; }
.block-container { max-width: 1160px; padding-top: 3.5rem; }
h1,h2,h3 { color: var(--head); }
[data-testid="stPlotlyChart"] { border-radius: 16px; overflow: hidden; }
.stApp [data-testid="stMultiSelect"] input { background: transparent !important; }
.stApp [data-testid="stMultiSelect"] div:has(> input), .stApp [data-testid="stMultiSelect"] [data-baseweb="select"] div { background: transparent !important; }
.stApp h3 { font-size: 1.25rem; font-weight: 800; }

/* header */
.brand { font-size: 1.7rem; font-weight: 800; color: var(--head); white-space: nowrap; }
.brand span { color: var(--gold); }
.st-key-nav { background: var(--card); border: 1px solid var(--border); border-radius: 999px; padding: .35rem; box-shadow: 0 4px 14px var(--shadow); margin-bottom: 1rem; }
[class*="st-key-nav_"] a, .st-key-chat_link a { justify-content: center; border-radius: 999px; padding: .4rem .8rem; transition: background .15s; }
[class*="st-key-nav_"] a:hover { background: var(--soft); }
[class*="st-key-nav_on_"] a, [class*="st-key-nav_on_"] a:hover { background: var(--primary); }
.stApp [class*="st-key-nav_on_"] a * { color: var(--on-primary) !important; }
.st-key-chat_link a { border: 1px solid var(--primary); }

/* buttons */
.stApp [data-testid^="stBaseButton-secondary"] { border-radius: 999px; border: 1px solid var(--border); background: var(--card); color: var(--fg); font-weight: 600; min-height: 2.6rem; transition: all .15s; }
.stApp [data-testid^="stBaseButton-secondary"]:hover:enabled { border-color: var(--primary); color: var(--primary); transform: translateY(-1px); }
.stApp [data-testid^="stBaseButton-primary"] { border-radius: 999px; border: 1px solid var(--primary); background: var(--primary); color: var(--on-primary); font-weight: 700; min-height: 2.6rem; transition: all .15s; }
.stApp [data-testid^="stBaseButton-primary"]:hover { filter: brightness(1.1); transform: translateY(-1px); }
.stApp [data-testid^="stBaseButton-primary"] p { color: var(--on-primary) !important; }
.stApp button:disabled { opacity: .5; }
.stApp button:focus-visible, .stApp a:focus-visible { outline: 3px solid var(--gold); outline-offset: 2px; }

/* home hero + search */
.hero { background: linear-gradient(135deg,#0F2A43,#0F766E); border-radius: 22px; padding: 2rem 2.2rem; margin-bottom: .8rem; }
.hero .h { font-size: 1.9rem; font-weight: 800; color: #fff; line-height: 1.35; }
.hero .s { color: #D7ECE9; margin-top: .3rem; }
[data-testid="stForm"] { background: var(--card); border: 1px solid var(--border); border-radius: 18px; padding: .8rem; box-shadow: 0 4px 14px var(--shadow); }

/* KPIs and cards */
.kpi { border-radius: 18px; padding: .9rem 1.2rem; background: var(--card); border: 1px solid var(--border); border-inline-start: 5px solid var(--gold); box-shadow: 0 4px 14px var(--shadow); margin-bottom: .6rem; }
.kpi .v { font-size: 1.6rem; font-weight: 800; color: var(--head); }
.kpi .l { color: var(--muted); font-size: .9rem; }
[class*="st-key-item_"], [class*="st-key-panel_"] { background: var(--card); border: 1px solid var(--border); border-radius: 18px; box-shadow: 0 4px 14px var(--shadow); padding: 1rem 1.1rem; }
[class*="st-key-item_"]:hover { border-color: var(--primary); }
.card { min-height: 175px; }
.rank { margin-bottom: .75rem; }
.rank .r { display: flex; justify-content: space-between; gap: .5rem; font-weight: 600; font-size: .92rem; color: var(--fg); }
.rank .bar { height: 6px; border-radius: 9px; background: var(--soft); margin-top: .25rem; }
.rank .bar i { display: block; height: 100%; border-radius: 9px; background: var(--primary); }
.card .p { font-size: 1.35rem; font-weight: 800; color: var(--primary); }
.card .t { color: var(--head); font-weight: 700; }
.card .m { color: var(--muted); margin: .2rem 0; }
.card .loc { color: var(--gold-text); font-weight: 700; }
.card .sub { color: var(--muted); font-size: .85rem; margin-top: .6rem; border-top: 1px solid var(--border); padding-top: .5rem; }
.badge { display: inline-block; background: #FEF3C7; color: #92400E; border-radius: 999px; padding: .05rem .6rem; font-size: .75rem; font-weight: 600; margin-bottom: .3rem; }
.card .thumb { display: flex; align-items: center; justify-content: space-between; background: var(--soft); border-radius: 12px; height: 56px; padding: 0 .9rem; margin-bottom: .7rem; font-size: 1.7rem; }
.card .thumb small { font-size: .8rem; font-weight: 700; color: var(--muted); }

@media (max-width: 640px) {
  .st-key-nav { border-radius: 18px; }
  .st-key-nav [data-testid="stHorizontalBlock"] { flex-direction: row; flex-wrap: wrap; gap: .25rem; }
  .st-key-nav [data-testid="stColumn"] { min-width: calc(33% - .25rem); width: auto; flex: 1 1 0; }
  .hero { padding: 1.3rem; }
  .hero .h { font-size: 1.4rem; }
}
"""
LIGHT = "--bg:#F7F5F0;--fg:#1E293B;--head:#0F2A43;--card:#FFFFFF;--border:#E5E0D5;--muted:#526071;--shadow:rgba(15,42,67,.07);--primary:#0F766E;--on-primary:#FFFFFF;--soft:#E6F2F0;--gold:#C8963E;--gold-text:#8A6420;"
DARK_EXTRA = """
[data-testid="stMultiSelect"] > div:last-child { filter: invert(.9) hue-rotate(180deg); }
[data-testid="stDataFrame"], [data-testid="stTable"], [data-testid="stPlotlyChart"] { filter: invert(.9) hue-rotate(180deg); }
[class*="st-key-panel_"] [data-testid="stPlotlyChart"] { filter: none; }
"""
DARK = "--bg:#0E1620;--fg:#E6EDF3;--head:#F1F5F9;--card:#172231;--border:#2B3A4D;--muted:#9FB0C3;--shadow:rgba(0,0,0,.35);--primary:#2DD4BF;--on-primary:#06231F;--soft:#1F3042;--gold:#D9AA55;--gold-text:#E4BC72;"
WIDGETS = """
.stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, [data-testid="stMetricValue"],
[data-testid="stMetricLabel"], [data-testid="stCaptionContainer"], [data-testid="stWidgetLabel"] * { color: var(--fg) !important; }
input, textarea, [data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"] {
  background: var(--card) !important; color: var(--fg) !important; border-color: var(--border) !important; }
[data-baseweb="popover"] *, [role="listbox"] * { background: var(--card); color: var(--fg); }
[data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--border); }
[data-testid="stTextInputRootElement"], [data-testid="stTextInput"] [data-baseweb] { border-color: var(--border) !important; }
input::placeholder, textarea::placeholder { color: var(--muted) !important; opacity: 1; }
[data-baseweb="select"] svg { fill: var(--fg); }
[data-baseweb="select"] div { background-color: var(--card) !important; }
[data-testid="stTextInputRootElement"], [data-testid="stSelectbox"] div:has(> input) {
  background: var(--card) !important; border-color: var(--border) !important; }
[data-testid="stSelectbox"] button, [data-testid="stSelectbox"] svg { color: var(--fg) !important; }
"""
RTL = ".stApp { direction: rtl; } [data-testid='stCheckbox'] label > div:first-of-type { direction: ltr; } .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .card, .kpi, .hero { text-align: right; }"


# Streamlit's own widgets (tables, charts, multiselect) take their colors from its theme, not from CSS.
# Setting it here means they never fall back to the computer's black theme, with or without config.toml.
THEME = {
    "theme.base": "light",
    "theme.primaryColor": "#0F766E",
    "theme.backgroundColor": "#EEF7F5",           # soft mint: tables, charts, inputs
    "theme.secondaryBackgroundColor": "#DCEFEB",  # table headers, menus
    "theme.textColor": "#0F2A43",
    "theme.borderColor": "#C5E0DA",
    "theme.dataframeHeaderBackgroundColor": "#CDE7E2",
    "theme.chartCategoricalColors": ["#0F766E", "#C8963E", "#3B6EA8", "#C8605A", "#7C5C99"],
}


_THEME_DONE = False


def apply_theme():
    global _THEME_DONE
    if _THEME_DONE:
        return
    _THEME_DONE = True
    changed = False
    for key, value in THEME.items():
        try:
            if st_config.get_option(key) != value:
                st_config.set_option(key, value)
                changed = True
        except Exception:  # option not known to this Streamlit version
            pass
    if changed:
        st.rerun()  # the browser picks up the theme on the next run


pg = logic.page_path  # page file lookup that ignores number prefixes


def lang() -> str:
    return st.session_state.setdefault("lang", "en")


def dark() -> bool:
    return st.session_state.setdefault("dark", False)


def accent() -> str:
    return "#2DD4BF" if dark() else "#0F766E"


def _toggle_dark():
    st.session_state["dark"] = not dark()


def t(key: str) -> str:
    return T[lang()].get(key, key)


def _set_lang():
    st.session_state["lang"] = "ar" if st.session_state["lang_radio"] == "العربية" else "en"


def setup(title: str = "Aqarak"):
    st.set_page_config(page_title=title, page_icon="🏠", layout="wide", initial_sidebar_state="collapsed")
    go = st.session_state.pop("_go", None)  # set by the card buttons (they live in a fragment)
    if go:
        st.switch_page(pg(go))
    apply_theme()
    px.defaults.color_discrete_sequence = THEME["theme.chartCategoricalColors"]  # charts split by city etc.
    pio.templates.default = "plotly_dark" if dark() else "plotly_white"
    css = f":root{{{DARK if dark() else LIGHT}}}{BASE}{WIDGETS}{DARK_EXTRA if dark() else ''}{RTL if lang() == 'ar' else ''}"
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    # which page called setup(), so the menu can highlight it
    current = re.sub(r"^\d+[_ -]*", "", Path(sys._getframe(1).f_code.co_filename).stem).lower()
    c1, c2, c3, c4 = st.columns([3, 1.7, 1.2, .6], vertical_alignment="center")
    c1.markdown('<div class="brand">🏠 Aqa<span>rak</span> · عقارك</div>', unsafe_allow_html=True)
    c2.radio("lang", ["English", "العربية"], index=0 if lang() == "en" else 1, horizontal=True,
             label_visibility="collapsed", key="lang_radio", on_change=_set_lang)
    with c3.container(key="chat_link"):
        st.page_link(pg("Chat"), label=t("chat"), icon="💬", width="stretch")
    c4.button("☀️" if dark() else "🌙", key="theme_btn", on_click=_toggle_dark, help="Dark / Light",
              width="stretch")
    items = [("app", "app.py", "home", "🏠")] + [
        (name.lower(), pg(name), key, icon) for name, key, icon in (
            ("Browse", "browse", "🔎"), ("Listing", "listing", "🏢"),
            ("Compare", "compare", "⚖️"), ("Insights", "insights", "📊"))]
    with st.container(key="nav"):
        for col, (stem, path, key, icon) in zip(st.columns(len(items)), items):
            with col.container(key=f"nav_{'on' if stem == current else 'off'}_{key}"):
                st.page_link(path, label=t(key), icon=icon, width="stretch")


@st.cache_data(show_spinner=False)
def listings() -> pd.DataFrame:
    df = logic.load_listings()
    if not df.empty:  # built once here, not on every rerun
        hay = df["title"].fillna("").astype(str)  # fillna first: missing values are not strings in pandas 3
        for col in ("city", "area", "type", "developer"):
            hay = hay + " " + df[col].fillna("").astype(str)
        df["hay"] = hay.str.lower()
    return df


@st.cache_data(show_spinner=False)
def rentals() -> pd.DataFrame:
    return logic.load_rentals()


def need_data(df: pd.DataFrame) -> bool:
    if df.empty:
        st.error(t("no_data"))
        st.stop()
    return True


TYPE_ICON = {"apartment": "🏢", "villa": "🏡", "townhouse": "🏘️", "twin house": "🏘️", "penthouse": "🌇",
             "duplex": "🏬", "studio": "🛋️", "chalet": "🏖️"}


def card_html(r: pd.Series) -> str:
    e = lambda v: html.escape(str(v))
    ok = lambda v: pd.notna(v) and str(v) != ""
    title = r["title"] if ok(r["title"]) else " · ".join(str(x) for x in (r["type"], r["area"]) if ok(x))
    bits = [f"{int(r['beds'])} {t('beds')}" if ok(r["beds"]) else "", f"{r['size']:,.0f} m²" if ok(r["size"]) else ""]
    meta = " · ".join([e(r["type"]) if ok(r["type"]) else ""] + [b for b in bits if b] ).strip(" ·")
    loc = ", ".join(e(x) for x in (r["area"], r["city"]) if ok(x))
    sub = f"{t('ppsqm')}: {logic.fmt_money(r['ppsqm'])}" if ok(r["ppsqm"]) else ""
    badge = f'<div class="badge">{t("demo")}</div>' if r["synthetic"] else ""
    icon = TYPE_ICON.get(str(r["type"]).lower(), "🏠")
    thumb = f'<div class="thumb"><span>{icon}</span><small>{e(r["type"]) if ok(r["type"]) else ""}</small></div>'
    return (f'<div class="card">{thumb}{badge}<div class="p">{logic.fmt_money(r["price"])}</div>'
            f'<div class="t">{e(title)}</div><div class="m">{meta}</div><div class="loc">{loc}</div>'
            f'<div class="sub">{sub}</div></div>')


def ranking(counts: pd.Series) -> str:
    """Names with a count and a proportional bar (plain HTML, so it follows the app's colors)."""
    top = counts.max()
    return "".join(
        f'<div class="rank"><div class="r"><span>{html.escape(str(name))}</span><span>{n:,}</span></div>'
        f'<div class="bar"><i style="width:{n / top * 100:.0f}%"></i></div></div>' for name, n in counts.items())


@st.fragment
def grid(df: pd.DataFrame, prefix: str, ncols: int = 3):
    """Listing cards. A fragment, so pressing Compare redraws only the cards, not the whole page."""
    cmp_ids = st.session_state.setdefault("cmp", [])
    rows = list(df.iterrows())
    for i in range(0, len(rows), ncols):
        cols = st.columns(ncols)
        for col, (_, r) in zip(cols, rows[i:i + ncols]):
            with col.container(key=f"item_{prefix}_{r['id']}"):
                st.markdown(card_html(r), unsafe_allow_html=True)
                b1, b2 = st.columns(2)
                if b1.button(t("view"), key=f"{prefix}_v_{r['id']}", width="stretch", type="primary"):
                    st.session_state["sel"] = r["id"]
                    st.session_state["_go"] = "Listing"
                    st.rerun()  # whole app; setup() on the next run opens the listing page
                added = r["id"] in cmp_ids
                if b2.button(t("in_cmp") if added else t("add_cmp"), key=f"{prefix}_c_{r['id']}",
                             width="stretch", disabled=added or len(cmp_ids) >= 4):
                    cmp_ids.append(r["id"])
                    st.rerun(scope="fragment")


@st.cache_resource(show_spinner=False)
def semantic_index():
    import semantic
    return semantic.build_matrix(listings())


@st.cache_data(show_spinner=False)
def reference() -> pd.DataFrame:
    return logic.load_reference()


def neighborhood_map(mf: pd.DataFrame, key: str):
    """Bubble map; returns the clicked neighborhood (English name as in the data) or None."""
    import plotly.express as px
    d = mf.copy()
    d["label"] = d["area"]
    if lang() == "ar":
        d["label"] = d["name_ar"].where(d["name_ar"].notna() & (d["name_ar"] != ""), d["area"])
    d["ppsqm"] = d["ppsqm"].fillna(d["ppsqm"].median())
    kw = dict(lat="lat", lon="lon", size="n", color="ppsqm", hover_name="label", custom_data=["area"],
              hover_data={"n": True, "ppsqm": ":,.0f", "lat": False, "lon": False}, size_max=36, zoom=4.6,
              center={"lat": 29.6, "lon": 31.3}, color_continuous_scale="YlOrRd",
              labels={"n": t("count"), "ppsqm": t("ppsqm")})
    style = "carto-darkmatter" if dark() else "carto-positron"
    fig = px.scatter_map(d, map_style=style, **kw) if hasattr(px, "scatter_map") else \
        px.scatter_mapbox(d, mapbox_style=style, **kw)
    fig.update_layout(height=470, margin=dict(l=0, r=0, t=0, b=0))
    ev = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode="points", key=key)
    pts = (ev or {}).get("selection", {}).get("points", []) if hasattr(ev, "get") else []
    if pts and pts[0].get("customdata"):
        return pts[0]["customdata"][0]
    return None


@st.cache_data(show_spinner=False, max_entries=64)
def semantic_scores(query: str) -> pd.Series:
    """Embedding similarity per listing, cached per query so changing a filter does not re-run the model."""
    import semantic
    return semantic.scores(semantic_index(), query)


def debug_time(start: float):
    """Show the page-run time when AQARAK_DEBUG=1 is set in .env."""
    if os.getenv("AQARAK_DEBUG") == "1":
        st.caption(f"⏱ page run: {time.perf_counter() - start:.2f}s")