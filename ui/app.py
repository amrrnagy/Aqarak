import pandas as pd
import plotly.express as px
import streamlit as st

import lib, logic
from lib import t

lib.setup("Aqarak")
df = lib.listings()
lib.need_data(df)
real = logic.real_only(df)

left, mid, right = st.columns([1.1, 2.2, 1.1])

with left:  # search
    with st.container(border=True):
        q = st.text_input("q_home", placeholder=t("search_ph"), label_visibility="collapsed")
        if st.button(t("search"), type="primary", use_container_width=True):
            st.session_state["q"] = q
            st.switch_page(lib.pg("Browse"))

with mid:  # featured
    st.subheader(t("featured"))
    feat = real.sort_values("demand", ascending=False) if real["demand"].notna().any() else real
    lib.grid(feat.head(2), "home", ncols=2)

with right:  # KPIs
    for v, l in [(f"{len(real):,}", t("kpi_listings")),
                 (logic.fmt_money(real["ppsqm"].median()), t("kpi_ppsqm")),
                 (str(real["city"].nunique()), t("kpi_cities"))]:
        st.markdown(f'<div class="kpi"><div class="v">{v}</div><div class="l">{l}</div></div>', unsafe_allow_html=True)

a, b = st.columns([2, 1])
with a:
    st.subheader(t("top_areas"))
    g = (real.groupby("area").agg(n=("id", "count"), m=("ppsqm", "median")).nlargest(10, "n")
         .reset_index().sort_values("m"))
    fig = px.bar(g, x="m", y="area", orientation="h", color_discrete_sequence=[lib.accent()],
                 labels={"m": t("ppsqm"), "area": ""})
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
with b:
    st.subheader(t("top_devs"))
    d = real.dropna(subset=["developer"]).groupby("developer").size().nlargest(8).reset_index(name=t("count"))
    st.dataframe(d.rename(columns={"developer": t("developer")}), hide_index=True, use_container_width=True)