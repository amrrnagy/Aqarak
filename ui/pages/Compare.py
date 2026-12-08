import pandas as pd
import plotly.express as px
import streamlit as st

import lib, logic
from lib import t

lib.setup("Aqarak · Compare")
df = lib.listings()
lib.need_data(df)
lab = {r["id"]: f"{r['id']} · {r['area']} · {logic.fmt_money(r['price'])}" for _, r in df.iterrows()}
picked = st.multiselect(t("pick"), list(lab), default=[i for i in st.session_state.get("cmp", []) if i in lab],
                        format_func=lab.get, max_selections=4)
st.session_state["cmp"] = picked
if len(picked) < 2:
    st.info(t("cmp_empty"))
    st.stop()
sub = df[df["id"].isin(picked)].set_index("id").loc[picked]
cols = [("type", t("type")), ("city", t("city")), ("area", t("area")), ("size", t("size")), ("beds", t("beds")),
        ("baths", t("baths")), ("price", t("price")), ("ppsqm", t("ppsqm")), ("completion", t("completion")),
        ("developer", t("developer")), ("down", t("down"))]
tbl = sub[[c for c, _ in cols]].rename(columns=dict(cols)).T
st.dataframe(tbl.astype(str).fillna("—").replace({"<NA>": "—", "nan": "—", "None": "—"}), width="stretch")
if sub["synthetic"].any():
    st.caption("⚠ " + t("demo") + ": " + ", ".join(sub.index[sub["synthetic"]]))
c = st.columns(3)
for col, (k, name) in zip(c, [("price", t("price")), ("ppsqm", t("ppsqm")), ("size", t("size"))]):
    fig = px.bar(sub.reset_index(), x="id", y=k, color_discrete_sequence=[lib.accent()], labels={k: name, "id": ""})
    fig.update_layout(height=300, margin=dict(l=0, r=0, t=30, b=0), title=name)
    col.plotly_chart(fig, width="stretch")