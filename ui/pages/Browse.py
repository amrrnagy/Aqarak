import pandas as pd
import streamlit as st

import lib, logic, semantic
from lib import t

lib.setup("Aqarak · Browse")
df = lib.listings()
lib.need_data(df)
PAGE = 12

with st.container(border=True):
    c = st.columns([2, 1, 1, 1])
    q = c[0].text_input(t("search"), key="q", placeholder=t("search_ph"))
    city = c[1].selectbox(t("city"), [t("all")] + sorted(df["city"].dropna().unique()))
    areas = df if city == t("all") else df[df["city"] == city]
    area = c[2].selectbox(t("area"), [t("all")] + sorted(areas["area"].dropna().unique()))
    typ = c[3].selectbox(t("type"), [t("all")] + sorted(df["type"].dropna().unique()))
    c = st.columns([2, 2, 1, 2, 1])
    pmax = int(df["price"].max())
    lo, hi = c[0].slider(t("price"), 0, pmax, (0, pmax), step=max(pmax // 200, 1000))
    smax = int(df["size"].max())
    slo, shi = c[1].slider(t("size"), 0, smax, (0, smax))
    bmin = c[2].selectbox(t("beds"), [0, 1, 2, 3, 4, 5], format_func=lambda x: t("any") if x == 0 else f"{x}+")
    comp_opts = sorted(df["completion"].dropna().unique())
    comp = c[3].multiselect(t("completion"), comp_opts)
    smart_ok = semantic.available()
    smart = st.toggle(t("smart"), value=smart_ok, help=t("smart_help"))
    if smart and not smart_ok:
        st.caption(t("smart_missing"))
    use_smart = bool(q) and smart and smart_ok
    sort = c[4].selectbox(t("sort"), (["s_relevance"] if use_smart else []) + ["s_price_asc", "s_price_desc", "s_ppsqm", "s_new"],
                          format_func=t)
    demo = st.toggle(t("incl_demo"), value=True)

f = df
if not demo:
    f = logic.real_only(f)
scores = None
if use_smart:
    with st.spinner(t("smart_loading")):
        scores = semantic.scores(lib.semantic_index(), q)
elif q:
    hay = f[["title", "city", "area", "type", "developer"]].astype(str).agg(" ".join, axis=1).str.lower()
    f = f[hay.str.contains(q.lower(), regex=False)]
if city != t("all"): f = f[f["city"] == city]
if typ != t("all"): f = f[f["type"] == typ]
f = f[f["price"].between(lo, hi) & (f["size"].between(slo, shi) | f["size"].isna())]
if bmin: f = f[f["beds"] >= bmin]
if comp: f = f[f["completion"].isin(comp)]

# neighborhood map: shows every neighborhood that matches the filters above (except neighborhood itself)
sel_area = None
ref = lib.reference()
with st.expander(t("map_title"), expanded=True):
    mf, no_coords = logic.map_frame(f, ref)
    if mf.empty:
        st.info(t("no_data") if ref.empty else t("no_results"))
    else:
        st.caption(t("map_hint"))
        v = st.session_state.get("map_v", 0)
        sel_area = lib.neighborhood_map(mf, key=f"nbmap_{v}")
        if no_coords:
            st.caption(f"{no_coords} {t('map_nocoords')}")
        if sel_area:
            c1, c2 = st.columns([4, 1])
            c1.success(f"{t('map_on')}: {sel_area}")
            if c2.button(t("map_clear")):
                st.session_state["map_v"] = v + 1
                st.rerun()
if sel_area:
    f = f[f["area"] == sel_area]
elif area != t("all"):
    f = f[f["area"] == area]
if scores is not None:
    f = f.assign(_s=f["id"].map(scores)).nlargest(60, "_s")
f = {"s_relevance": f.sort_values("_s", ascending=False) if "_s" in f else f, "s_price_asc": f.sort_values("price"), "s_price_desc": f.sort_values("price", ascending=False),
     "s_ppsqm": f.sort_values("ppsqm"), "s_new": f.sort_values("date", ascending=False)}[sort]

pages = max(1, -(-len(f) // PAGE))
p = st.number_input(t("page"), 1, pages, 1)
st.caption(f"{len(f):,} {t('results')} · {t('page')} {p}/{pages}")
if f.empty:
    st.info(t("no_results"))
lib.grid(f.iloc[(p - 1) * PAGE: p * PAGE], "br")