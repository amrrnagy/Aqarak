import pandas as pd
import streamlit as st

import lib, logic
from lib import t

lib.setup("Aqarak · Listing")
df = lib.listings()
lib.need_data(df)
sel = st.session_state.get("sel")
if sel is None or sel not in set(df["id"]):
    st.info(t("select_first"))
    st.page_link(lib.pg("Browse"), label=t("browse"), icon="🔎")
    st.stop()
r = df[df["id"] == sel].iloc[0]

left, right = st.columns([3, 2])
with left:
    st.markdown(lib.card_html(r), unsafe_allow_html=True)
    fields = [("type", "type"), ("city", "city"), ("area", "area"), ("size", "size"), ("beds", "beds"), ("baths", "baths"),
              ("price", "price"), ("ppsqm", "ppsqm"), ("completion", "completion"), ("developer", "developer"),
              ("down", "down"), ("date", "date")]
    rows = {t(k): (logic.fmt_money(r[c]) if c in ("price", "ppsqm", "down") else r[c]) for k, c in fields if pd.notna(r[c])}
    st.table(pd.Series(rows, name="").astype(str))
    if r["synthetic"]:
        st.warning(t("demo_warn"))
    else:
        if pd.notna(r["date"]):
            st.caption(f"{t('as_of')}: {r['date']}")
        if pd.notna(r["url"]):
            st.link_button(t("bayut"), str(r["url"]))
        st.caption(t("source"))
    if st.button(t("add_cmp")) and sel not in st.session_state.setdefault("cmp", []) and len(st.session_state["cmp"]) < 4:
        st.session_state["cmp"].append(sel)
        st.toast("✓")

with right:
    st.caption(t("scenario"))
    with st.container(border=True):
        st.subheader(t("calc_inst"))
        dp0 = float(round(r["down"] / r["price"] * 100, 1)) if pd.notna(r["down"]) and r["price"] else 10.0
        dp = st.number_input(t("down_pct"), 0.0, 90.0, min(dp0, 90.0), 0.5)
        yrs = st.number_input(t("years"), 1, 30, 7)
        rate = st.number_input(t("rate"), 0.0, 40.0, 0.0, 0.5)
        if pd.notna(r["price"]):
            st.metric(t("monthly"), logic.fmt_money(logic.monthly_payment(r["price"], dp, yrs, rate)))
    with st.container(border=True):
        st.subheader(t("calc_roi"))
        rent0 = logic.median_rent(lib.rentals(), r["area"], r["beds"])
        rent = st.number_input(t("rent"), 0.0, 5_000_000.0, float(rent0 or 0), 1000.0)
        if rent0:
            st.caption(t("rent_hint"))
        g = st.number_input(t("apprec"), 0.0, 40.0, 5.0, 0.5)
        h = st.number_input(t("horizon"), 1, 30, 5)
        if pd.notna(r["price"]):
            o = logic.roi_estimate(r["price"], rent, g, h)
            m = st.columns(2)
            m[0].metric(t("gross_yield"), f"{o['gross_yield_pct']}")
            m[1].metric(t("total_ret"), f"{o['total_return_pct']}")
            st.caption(f"{t('future_value')}: {logic.fmt_money(o['future_value'])} · {t('total_gain')}: {logic.fmt_money(o['total_gain'])}")

st.subheader(t("similar"))
lib.grid(logic.similar(df, r), "sim", ncols=4)