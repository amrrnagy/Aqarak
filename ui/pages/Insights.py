import pandas as pd
import plotly.express as px
import streamlit as st

import lib, logic
from lib import t

lib.setup("Aqarak · Insights")
df = lib.listings()
lib.need_data(df)
real = logic.real_only(df)

st.subheader(t("top_areas"))
g = real.groupby(["area", "city"]).agg(n=("id", "count"), m=("ppsqm", "median")).reset_index()
g = g[g["n"] >= 5].nlargest(20, "m").sort_values("m")
fig = px.bar(g, x="m", y="area", color="city", orientation="h", labels={"m": t("ppsqm"), "area": ""})
fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0))
st.plotly_chart(fig, use_container_width=True)

st.subheader(t("rent_vs_price"))
rent = lib.rentals()
if rent.empty:
    st.info(t("no_data"))
else:
    s = real.groupby("area").agg(price=("price", "median"), n=("id", "count"))
    r = rent.groupby("area").agg(rent=("price", "median"), rn=("id", "count"))
    j = s.join(r, how="inner")
    j = j[(j["n"] >= 5) & (j["rn"] >= 5)].reset_index()
    j["yield_pct"] = (j["rent"] * 12 / j["price"] * 100).round(2)
    fig = px.scatter(j, x="price", y="rent", size="n", hover_name="area", hover_data=["yield_pct"],
                     labels={"price": t("price"), "rent": t("rent")}, color_discrete_sequence=["#C8963E"])
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
    st.caption(t("yield_note"))

st.subheader(t("dev_score"))
d = real.dropna(subset=["developer"]).groupby("developer").agg(
    **{t("count"): ("id", "count"), t("ppsqm"): ("ppsqm", "median")}).sort_values(t("count"), ascending=False)
st.dataframe(d.round(0), use_container_width=True)

fin = logic.load_demo_table("developer_financials.csv")
if not fin.empty:
    st.subheader(t("dev_fin"))
    st.warning(t("demo_fin"))
    st.dataframe(fin, hide_index=True, use_container_width=True)