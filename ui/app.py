import pandas as pd
import plotly.express as px
import streamlit as st

import lib, logic
from lib import t

lib.setup("Aqarak")
df = lib.listings()
lib.need_data(df)
real = logic.real_only(df)

st.markdown(f'<div class="hero"><div class="h">{t("hero")}</div><div class="s">{t("hero_sub")}</div></div>',
            unsafe_allow_html=True)

with st.form("home_search"):  # a form, so pressing Enter searches too
    box, btn = st.columns([5, 1], vertical_alignment="center")
    q = box.text_input("q_home", placeholder=t("search_ph"), label_visibility="collapsed")
    if btn.form_submit_button(t("search"), type="primary", use_container_width=True):
        st.session_state["q"] = q
        st.switch_page(lib.pg("Browse"))

kpis = [(f"{len(real):,}", t("kpi_listings")),
        (logic.fmt_money(real["ppsqm"].median()), t("kpi_ppsqm")),
        (str(real["city"].nunique()), t("kpi_cities"))]
for col, (v, l) in zip(st.columns(3), kpis):
    col.markdown(f'<div class="kpi"><div class="v">{v}</div><div class="l">{l}</div></div>', unsafe_allow_html=True)

st.subheader(t("featured"))
feat = real.sort_values("demand", ascending=False) if real["demand"].notna().any() else real
lib.grid(feat.head(3), "home", ncols=3)

a, b = st.columns([2, 1])
with a.container(key="panel_areas"):
    st.subheader(t("top_areas"))
    g = (real.groupby("area").agg(n=("id", "count"), m=("ppsqm", "median")).nlargest(10, "n")
         .reset_index().sort_values("m"))
    fig = px.bar(g, x="m", y="area", orientation="h", color_discrete_sequence=[lib.accent()],
                 text_auto=",.0f", labels={"m": t("ppsqm"), "area": ""})
    fig.update_traces(textposition="inside", marker_cornerradius=6)
    fig.update_layout(height=400, margin=dict(l=0, r=0, t=0, b=0), bargap=.3,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(ticksuffix="  ")
    # theme=None: follow the app's light/dark template, not the computer's
    st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})
with b.container(key="panel_devs"):
    st.subheader(t("top_devs"))
    d = real.dropna(subset=["developer"]).groupby("developer").size().nlargest(8)
    st.markdown(lib.ranking(d), unsafe_allow_html=True)