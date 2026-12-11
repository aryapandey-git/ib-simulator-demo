import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from engine import (  # noqa: E402
    PLAN_DEFAULTS,
    get_inputs,
    latest_version,
    new_ap_check,
    run_engine,
    summarise,
)

st.set_page_config(page_title="2027 IB Revenue Simulator", layout="wide")

# Tighter sidebar spacing so the drivers fit on screen without scrolling
st.markdown("""
<style>
section[data-testid="stSidebar"] h2 { margin-top: 0.2rem; margin-bottom: 0.3rem; font-size: 1.3rem; }
section[data-testid="stSidebar"] div[data-testid="stNumberInput"] { margin-bottom: -0.4rem; }
</style>
""", unsafe_allow_html=True)

st.title("2027 IB Revenue Simulator")
st.caption("All values in ₹ crore. Supplies, Parts and Service. Change the drivers in the sidebar.")

version = latest_version()
if version:
    st.caption(f"Data version {version[0]}, loaded {version[1]}")

# ---- Who the IB managers are, and which zone and technology each one covers ----
LEADER = "All India (business leader)"
BASE_ROWS = get_inputs()["base"]
ALL_MANAGERS = sorted(BASE_ROWS["ibm"].unique())


def assignment(manager):
    rows = BASE_ROWS[BASE_ROWS["ibm"] == manager]
    return sorted(rows["zone"].unique()), sorted(rows["tech"].unique())


def apply_manager():
    """When an IB manager is chosen, sets Zone and Technology to that manager's area."""
    manager = st.session_state["view_as"]
    if manager == LEADER:
        st.session_state["zone_sel"] = "All"
        st.session_state["tech_sel"] = "All"
        return
    zones, techs = assignment(manager)
    st.session_state["zone_sel"] = zones[0] if len(zones) == 1 else "All"
    st.session_state["tech_sel"] = techs[0] if len(techs) == 1 else "All"


for key, value in {"view_as": LEADER, "zone_sel": "All", "tech_sel": "All", "class_sel": "All"}.items():
    st.session_state.setdefault(key, value)

# ---- Starting values (Stimulator 2027 plan) ----
DEFAULTS = {
    "churn": round(PLAN_DEFAULTS["retention_loss"] * 100, 2),
    "regain": round(PLAN_DEFAULTS["regain"] * 100, 2),
    "price": round(PLAN_DEFAULTS["price"] * 100, 2),
    "new_ap": int(PLAN_DEFAULTS["new_ap_machines"]),
}

for name, value in DEFAULTS.items():
    st.session_state.setdefault(name, value)


def reset_drivers():
    for name, value in DEFAULTS.items():
        st.session_state[name] = value


# ---- Sidebar: IB manager (top) ----
st.sidebar.header("IB manager")
view_as = st.sidebar.selectbox(
    "View as", [LEADER] + ALL_MANAGERS, key="view_as", on_change=apply_manager,
    help="Choose an IB manager to see only their business. Zone and Technology are set to their area.",
)
is_leader = view_as == LEADER

# ---- Sidebar: drivers ----
st.sidebar.header("Drivers")

churn_pct = st.sidebar.number_input(
    "Revenue lost to churn (%)", min_value=0.0, max_value=20.0, step=0.05, format="%.2f",
    key="churn", help="Share of 2026 revenue expected to be lost next year.",
)
regain_pct = st.sidebar.number_input(
    "Lost revenue won back (%)", min_value=0.0, max_value=5.0, step=0.05, format="%.2f",
    key="regain", help="Share of the lost revenue recovered through regain.",
)
price_pct = st.sidebar.number_input(
    "Price increase on supplies (%)", min_value=0.0, max_value=10.0, step=0.05, format="%.2f",
    key="price", help="Applied to supplies revenue only.",
)
new_ap = st.sidebar.number_input(
    "New AP machines in 2027", min_value=0, max_value=6000, step=25, format="%d",
    key="new_ap", help="New printers installed in 2027, spread across IB managers by current installed base.",
)

st.sidebar.button(
    "Reset to Stimulator values", on_click=reset_drivers, use_container_width=True,
    help="Puts all four drivers back to the Stimulator 2027 starting values.",
)

df_all = run_engine({
    "retention_loss": churn_pct / 100,
    "regain": regain_pct / 100,
    "price": price_pct / 100,
    "new_ap_machines": new_ap,
})

df = df_all if is_leader else df_all[df_all["ibm"] == view_as]

# ---- Filters: Zone, Technology, Customer class ----
col_zone, col_tech, col_class = st.columns(3)
zone = col_zone.selectbox("Zone", ["All"] + sorted(df["zone"].unique()), key="zone_sel")
tech = col_tech.selectbox("Technology", ["All"] + sorted(df["tech"].unique()), key="tech_sel")
cls = col_class.selectbox("Customer class", ["All"] + sorted(df["customer_class"].unique()), key="class_sel")


def apply_filters(frame, use_zone=True, use_tech=True, use_class=True):
    """Keeps only the rows that match the chosen filters. A filter can be left out."""
    out = frame
    if use_zone and zone != "All":
        out = out[out["zone"] == zone]
    if use_tech and tech != "All":
        out = out[out["tech"] == tech]
    if use_class and cls != "All":
        out = out[out["customer_class"] == cls]
    return out


view = apply_filters(df)

if view.empty:
    st.warning("No data for this combination of zone, technology and customer class.")
    st.stop()

s = summarise(view)
st.caption(f"Viewing as: {view_as} | Zone {zone} | Technology {tech} | Customer class {cls}")

# ---- Headline figures ----
st.subheader("Headline")
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("2026 base", f"{s['base']:,.2f}")
k2.metric("2027 projection", f"{s['proj_2027']:,.2f}")
k3.metric("Growth", f"{s['growth']:.2%}")
k4.metric("Target (13%)", f"{s['target']:,.2f}")
k5.metric("Gap to target", f"{s['gap']:,.2f}")

if is_leader and zone == "All" and tech == "All" and cls == "All":
    placed = df_all["new_printers"].sum()
    if new_ap > 0 and abs(new_ap - placed) > 1:
        st.info(
            f"{placed:,.0f} of {new_ap:,.0f} New AP machines could be placed against "
            "installed base in the same zone, technology and class. The rest have no matching base."
        )

# ---- Revenue bridge ----
st.subheader("Revenue bridge")
labels = ["2026 base", "Churn", "Regain", "Price increase", "New AP", "2027 projection"]
values = [s["base"], s["retention_loss"], s["regain"], s["price"], s["new_ap"], s["proj_2027"]]
fig = go.Figure(go.Waterfall(
    x=labels,
    y=values,
    measure=["absolute", "relative", "relative", "relative", "relative", "total"],
    text=[f"{v:,.2f}" for v in values],
    textposition="outside",
    increasing={"marker": {"color": "#C6A75E"}},
    decreasing={"marker": {"color": "#A34A3A"}},
    totals={"marker": {"color": "#1F2A44"}},
))
fig.update_layout(height=420, margin=dict(t=30, b=10), yaxis_title="₹ crore")
fig.update_yaxes(rangemode="tozero")
st.plotly_chart(fig)


# ---- Tables ----
def roll_up(frame, by):
    table = frame.groupby(by).agg(
        base=("base", "sum"),
        proj_2027=("proj_2027", "sum"),
        new_printers=("new_printers", "sum"),
    ).reset_index()
    table["growth"] = table["proj_2027"] / table["base"].where(table["base"] > 0) - 1
    return table.rename(columns={
        "zone": "Zone",
        "ibm": "IB manager",
        "tech": "Technology",
        "customer_class": "Customer class",
        "base": "2026 base",
        "proj_2027": "2027 projection",
        "new_printers": "New printers",
        "growth": "Growth %",
    })


def growth_colour(value):
    if pd.isna(value):
        return ""
    return "color: #2E7D32" if value >= 0 else "color: #A34A3A"


def show(table):
    st.dataframe(
        table.style.format({
            "2026 base": "{:,.2f}",
            "2027 projection": "{:,.2f}",
            "New printers": "{:,.0f}",
            "Growth %": "{:.2%}",
        }).map(growth_colour, subset=["Growth %"]),
        hide_index=True,
    )


st.subheader("By technology")
show(roll_up(apply_filters(df, use_tech=False), "tech").sort_values("2027 projection", ascending=False))

st.subheader("By zone")
show(roll_up(apply_filters(df, use_zone=False), "zone"))

st.subheader("By customer class")
show(roll_up(apply_filters(df, use_class=False), "customer_class").sort_values("2027 projection", ascending=False))

st.subheader("By IB manager")
show(roll_up(view, "ibm").sort_values("2027 projection", ascending=False))

# ---- New AP not placed (business leader only) ----
if is_leader:
    st.subheader("New AP not placed")
    st.caption(
        "Planned machines with no installed base in the same zone, technology and class. "
        "New AP is planned by zone, technology and class, so the IB manager filter does not apply here."
    )
    check = new_ap_check(df_all, new_ap)
    if zone != "All":
        check = check[check["zone"] == zone]
    if tech != "All":
        check = check[check["tech"] == tech]
    if cls != "All":
        check = check[check["customer_class"] == cls]

    not_placed = check[check["unplaced"] > 0.5].sort_values("unplaced", ascending=False)
    if not_placed.empty:
        st.success("All planned New AP machines are placed for this selection.")
    else:
        st.metric("Machines not placed", f"{not_placed['unplaced'].sum():,.0f}")
        st.dataframe(
            not_placed.rename(columns={
                "zone": "Zone",
                "tech": "Technology",
                "customer_class": "Customer class",
                "planned": "Planned machines",
                "placed": "Placed machines",
                "unplaced": "Not placed",
            }).style.format({
                "Planned machines": "{:,.0f}",
                "Placed machines": "{:,.0f}",
                "Not placed": "{:,.0f}",
            }),
            hide_index=True,
        )

with st.expander("What each driver means"):
    st.markdown("""
- **Revenue lost to churn:** the share of 2026 revenue expected to be lost next year.
- **Lost revenue won back:** the share of that lost revenue recovered through regain.
- **Price increase on supplies:** applied to supplies revenue only.
- **New AP machines:** new printers installed in 2027. They are spread across IB managers in proportion to their current installed base. Each new printer earns the average revenue per machine in its group, counted at half a year's revenue in year one.
""")