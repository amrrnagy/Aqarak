"""Shared Streamlit pieces: language, styling, header, listing cards."""
from __future__ import annotations

import html
import os

import pandas as pd
import plotly.io as pio
import streamlit as st

import logic

T = {
 "en": dict(home="Home", browse="Browse", listing="Listing", compare="Compare", insights="Market insights",
  chat="Chat", search_ph="Search area, city, developer…", search="Search", kpi_listings="Listings",
  kpi_ppsqm="Median price / sqm", kpi_cities="Cities", featured="Featured listings", top_areas="Top neighborhoods (median price / sqm)",
  top_devs="Top developers (by listings)", city="City", area="Neighborhood", type="Type", price="Price (EGP)",
  size="Size (sqm)", beds="Bedrooms", baths="Bathrooms", completion="Completion", all="All", any="Any", sort="Sort by",
  s_price_asc="Price: low to high", s_price_desc="Price: high to low", s_ppsqm="Price per sqm", s_new="Newest",
  view="View", add_cmp="Compare", in_cmp="Added", demo="Demo data", no_results="No listings match these filters.",
  page="Page", results="results", incl_demo="Include demo listings", ppsqm="Price / sqm", developer="Developer",
  down="Down payment", date="Listing date", as_of="Listing as of", bayut="View on Bayut", source="Source: Bayut (scraped Nov 2025–Mar 2026). Check the original listing for current price.",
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
 "ar": dict(home="الرئيسية", browse="تصفح", listing="العقار", compare="مقارنة", insights="تحليلات السوق",
  chat="المساعد", search_ph="ابحث عن منطقة، مدينة، مطوّر…", search="بحث", kpi_listings="عدد العقارات",
  kpi_ppsqm="متوسط سعر المتر", kpi_cities="المدن", featured="عقارات مميزة", top_areas="أهم المناطق (وسيط سعر المتر)",
  top_devs="أهم المطورين (حسب عدد العقارات)", city="المدينة", area="المنطقة", type="النوع", price="السعر (جنيه)",
  size="المساحة (م²)", beds="غرف النوم", baths="الحمامات", completion="حالة الإنجاز", all="الكل", any="أي", sort="ترتيب حسب",
  s_price_asc="السعر: الأقل أولاً", s_price_desc="السعر: الأعلى أولاً", s_ppsqm="سعر المتر", s_new="الأحدث",
  view="عرض", add_cmp="قارن", in_cmp="تمت الإضافة", demo="بيانات تجريبية", no_results="لا توجد عقارات مطابقة.",
  page="صفحة", results="نتيجة", incl_demo="إظهار العقارات التجريبية", ppsqm="سعر المتر", developer="المطوّر",
  down="المقدّم", date="تاريخ الإعلان", as_of="الإعلان بتاريخ", bayut="عرض على بيوت", source="المصدر: بيوت (بيانات من نوفمبر 2025 إلى مارس 2026). راجع الإعلان الأصلي للسعر الحالي.",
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
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700&display=swap');
html, body, .stApp, [class*="css"] { font-family: 'Cairo', sans-serif; }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"] { display: none; }
.block-container { max-width: 1200px; padding-top: 1rem; }
.logo { font-size: 2rem; }
.brand { text-align:center; font-size: 2.2rem; font-weight: 700; color: var(--head); letter-spacing: .5px; }
.brand span { color: #C8963E; }
.kpi { border-radius: 16px; padding: .9rem 1.1rem; background: linear-gradient(135deg,#0B2545,#13315C); color:#fff; margin-bottom:.6rem; }
.kpi .v { font-size: 1.7rem; font-weight: 700; }
.kpi .l { opacity:.8; font-size:.9rem; }
.card { border:1px solid var(--border); border-radius:16px; padding:1rem; background:var(--card); box-shadow:0 2px 8px var(--shadow); margin-bottom:.4rem; min-height:170px; }
.card .p { font-size:1.25rem; font-weight:700; color:var(--head); }
.card .m { color:var(--muted); margin:.2rem 0; }
.card .loc { color:#C8963E; font-weight:600; }
.card .sub { color:var(--muted); font-size:.85rem; margin-top:.3rem; }
.badge { display:inline-block; background:#FEF3C7; color:#92400E; border-radius:999px; padding:.05rem .6rem; font-size:.75rem; font-weight:600; margin-bottom:.3rem; }
h1,h2,h3 { color: var(--head); }
"""
LIGHT = "--bg:#FFFFFF;--fg:#1E293B;--head:#0B2545;--card:#FFFFFF;--border:#E3E8EF;--muted:#475569;--shadow:rgba(11,37,69,.06);"
DARK = "--bg:#0E1117;--fg:#E6EDF3;--head:#F1F5F9;--card:#161B22;--border:#30363D;--muted:#9AA7B4;--shadow:rgba(0,0,0,.4);"
DARK_WIDGETS = """
.stApp, [data-testid="stHeader"] { background: var(--bg); }
.stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, [data-testid="stMetricValue"],
[data-testid="stMetricLabel"], [data-testid="stCaptionContainer"], [data-testid="stWidgetLabel"] * { color: var(--fg) !important; }
input, textarea, [data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"] {
  background:#161B22 !important; color:var(--fg) !important; border-color:var(--border) !important; }
[data-baseweb="popover"] *, [role="listbox"] * { background:#161B22; color:var(--fg); }
.stButton > button { background:#161B22; color:var(--fg); border:1px solid var(--border); }
.stButton > button[kind="primary"] { background:#C8963E; color:#0E1117; border-color:#C8963E; }
[data-testid="stDataFrame"], [data-testid="stTable"] { filter: invert(.92) hue-rotate(180deg); }
[data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--border); }
"""
RTL = ".stApp { direction: rtl; } .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .card, .kpi { text-align: right; }"


pg = logic.page_path  # page file lookup that ignores number prefixes


def lang() -> str:
    return st.session_state.setdefault("lang", "en")


def dark() -> bool:
    return st.session_state.setdefault("dark", False)


def accent() -> str:
    return "#7FB2E5" if dark() else "#0B2545"


def _toggle_dark():
    st.session_state["dark"] = not dark()


def t(key: str) -> str:
    return T[lang()].get(key, key)


def _set_lang():
    st.session_state["lang"] = "ar" if st.session_state["lang_radio"] == "العربية" else "en"


def setup(title: str = "Aqarak"):
    st.set_page_config(page_title=title, page_icon="🏠", layout="wide", initial_sidebar_state="collapsed")
    pio.templates.default = "plotly_dark" if dark() else "plotly_white"
    css = f":root{{{DARK if dark() else LIGHT}}}{BASE}{DARK_WIDGETS if dark() else ''}{RTL if lang() == 'ar' else ''}"
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.3, 3, 1.3], vertical_alignment="center")
    with c1:
        st.markdown('<div class="logo">🏠</div>', unsafe_allow_html=True)
        st.radio("lang", ["English", "العربية"], index=0 if lang() == "en" else 1, horizontal=True,
                 label_visibility="collapsed", key="lang_radio", on_change=_set_lang)
    with c2:
        st.markdown('<div class="brand">Aqa<span>rak</span> · عقارك</div>', unsafe_allow_html=True)
    with c3:
        b1, b2 = st.columns([3, 1])
        b1.page_link(pg("Chat"), label=t("chat"), icon="💬", use_container_width=True)
        b2.button("☀️" if dark() else "🌙", key="theme_btn", on_click=_toggle_dark, help="Dark / Light")
    n = st.columns(5)
    n[0].page_link("app.py", label=t("home"), icon="🏠")
    n[1].page_link(pg("Browse"), label=t("browse"), icon="🔎")
    n[2].page_link(pg("Listing"), label=t("listing"), icon="🏢")
    n[3].page_link(pg("Compare"), label=t("compare"), icon="⚖️")
    n[4].page_link(pg("Insights"), label=t("insights"), icon="📊")
    st.divider()


@st.cache_data(show_spinner=False)
def listings() -> pd.DataFrame:
    return logic.load_listings()


@st.cache_data(show_spinner=False)
def rentals() -> pd.DataFrame:
    return logic.load_rentals()


def need_data(df: pd.DataFrame) -> bool:
    if df.empty:
        st.error(t("no_data"))
        st.stop()
    return True


def card_html(r: pd.Series) -> str:
    e = lambda v: html.escape(str(v))
    ok = lambda v: pd.notna(v) and str(v) != ""
    title = r["title"] if ok(r["title"]) else " · ".join(str(x) for x in (r["type"], r["area"]) if ok(x))
    bits = [f"{int(r['beds'])} {t('beds')}" if ok(r["beds"]) else "", f"{r['size']:,.0f} m²" if ok(r["size"]) else ""]
    meta = " · ".join([e(r["type"]) if ok(r["type"]) else ""] + [b for b in bits if b] ).strip(" ·")
    loc = ", ".join(e(x) for x in (r["area"], r["city"]) if ok(x))
    sub = f"{t('ppsqm')}: {logic.fmt_money(r['ppsqm'])}" if ok(r["ppsqm"]) else ""
    badge = f'<div class="badge">{t("demo")}</div>' if r["synthetic"] else ""
    return (f'<div class="card">{badge}<div class="p">{logic.fmt_money(r["price"])}</div>'
            f'<div class="m">{e(title)}</div><div class="m">{meta}</div><div class="loc">{loc}</div>'
            f'<div class="sub">{sub}</div></div>')


def grid(df: pd.DataFrame, prefix: str, ncols: int = 3):
    cmp_ids = st.session_state.setdefault("cmp", [])
    rows = list(df.iterrows())
    for i in range(0, len(rows), ncols):
        cols = st.columns(ncols)
        for col, (_, r) in zip(cols, rows[i:i + ncols]):
            with col:
                st.markdown(card_html(r), unsafe_allow_html=True)
                b1, b2 = st.columns(2)
                if b1.button(t("view"), key=f"{prefix}_v_{r['id']}", use_container_width=True):
                    st.session_state["sel"] = r["id"]
                    st.switch_page(pg("Listing"))
                added = r["id"] in cmp_ids
                if b2.button(t("in_cmp") if added else t("add_cmp"), key=f"{prefix}_c_{r['id']}",
                             use_container_width=True, disabled=added or len(cmp_ids) >= 4):
                    cmp_ids.append(r["id"])
                    st.rerun()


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
    ev = st.plotly_chart(fig, use_container_width=True, on_select="rerun", selection_mode="points", key=key)
    pts = (ev or {}).get("selection", {}).get("points", []) if hasattr(ev, "get") else []
    if pts and pts[0].get("customdata"):
        return pts[0]["customdata"][0]
    return None