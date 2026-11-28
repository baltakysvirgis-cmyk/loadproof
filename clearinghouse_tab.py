"""Streamlit tab for clearinghouse.py: portfolio over all plots + cross-buyer double spend."""
import streamlit as st

import clearinghouse
import ledger

COLORS = {"GREEN": "#2a9d8f", "YELLOW": "#e9c46a", "RED": "#d62828"}


def render():
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    st.subheader("🏦 Clearinghouse: every plot, every buyer, one ledger")
    st.caption("A buyer only sees its own paperwork. The clearinghouse runs the wood wallet over all plots and "
               "sees when the same load is sold twice. Waybills are SYNTHETIC; LT1 satellite data is REAL.")
    pf = clearinghouse.portfolio(plots, wb)
    c1, c2, c3 = st.columns(3)
    c1.metric("Plots", len(pf))
    c2.metric("Overdrawn plots", int((pf["balance m³"] < 0).sum()))
    c3.metric("Wood with no satellite cover", f"{-pf.loc[pf['balance m³'] < 0, 'balance m³'].sum():,.0f} m³")
    st.dataframe(pf.style.map(lambda v: f"background-color:{COLORS[v]};color:white" if v in COLORS else "",
                              subset=["verdict"]), hide_index=True, width="stretch")

    st.markdown("#### 🔁 Double spend across the market")
    resell = st.toggle("🧪 Simulate: the same LT1 load (W-1001) is also sold to a second buyer", key="ch_resell")
    data = clearinghouse.resell_to_second_buyer(wb, "W-1001") if resell else wb
    ds = clearinghouse.double_spends(data)
    if ds.empty:
        st.success("No load appears on more than one waybill.")
    else:
        cross = ds["kind"].str.startswith("CROSS-BUYER")
        (st.error if cross.any() else st.warning)(
            f"{len(ds)} load(s) presented more than once, {int(cross.sum())} of them to different buyers.")
        st.dataframe(ds, hide_index=True, width="stretch")
