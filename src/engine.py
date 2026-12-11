import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")

from create_db import DB_PATH  # noqa: E402
from load_data import (  # noqa: E402
    load_bridge_revenue,
    add_customer_class,
    load_installed_base,
    load_new_ap,
)

# Stimulator 2027 plan: the dashboard's starting values
PLAN_DEFAULTS = {
    "retention_loss": 0.05,   # share of 2026 revenue lost to churn
    "regain": 0.005,          # share of lost revenue won back
    "price": 0.02,            # price increase on supplies revenue
    "new_ap_machines": 3445,  # 2027 new AP machines (Stimulator plan)
    "new_ap_adj": 1.0,        # only used when new_ap_machines is None
    "ramp": 0.5,              # share of a new printer's annual revenue earned in year 1
    "target_growth": 0.13,    # management target (low end)
}

# Excel model values, used only to check the engine against the Excel file
EXCEL_CHECK = {
    **PLAN_DEFAULTS,
    "regain": 0.0083,
    "price": 0.025,
    "new_ap_machines": None,  # None = churn-workbook proxy, as in the Excel model
}

_inputs = {}


def build_base():
    """2026 base by IBM, zone, technology and customer class, with one column per category."""
    bridge = add_customer_class(load_bridge_revenue())
    base = bridge.pivot_table(
        index=["ibm", "zone", "tech", "customer_class"],
        columns="category",
        values="rev_cr",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    base.columns.name = None
    for col in ["Supplies", "Parts", "Service"]:
        if col not in base.columns:
            base[col] = 0
    base["base"] = base[["Supplies", "Parts", "Service"]].sum(axis=1)
    return base


def load_from_excel():
    """Reads the Excel source files. Used only by the refresh script."""
    return {
        "base": build_base(),
        "ib": load_installed_base(),
        "plan": load_new_ap(),
    }


def latest_version():
    """Returns (version_id, loaded_at, note) for the newest data in the database, or None if empty."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT MAX(version_id) FROM revenue_base").fetchone()
    info = None
    if row[0] is not None:
        info = conn.execute(
            "SELECT version_id, loaded_at, note FROM versions WHERE version_id = ?",
            (row[0],),
        ).fetchone()
    conn.close()
    return info


def load_from_db():
    """Reads the newest data version from the database."""
    info = latest_version()
    if info is None:
        raise RuntimeError("The database is empty. Run src\\refresh_db.py first.")
    version_id = info[0]

    conn = sqlite3.connect(DB_PATH)
    base = pd.read_sql(
        """
        SELECT ibm, zone, tech, customer_class,
               supplies_cr AS Supplies, parts_cr AS Parts,
               service_cr AS Service, base_cr AS base
        FROM revenue_base WHERE version_id = ?
        """,
        conn, params=(version_id,),
    )
    ib = pd.read_sql(
        """
        SELECT ibm, zone, tech, customer_class, ib_2025, ib_2026
        FROM installed_base WHERE version_id = ?
        """,
        conn, params=(version_id,),
    )
    plan = pd.read_sql(
        """
        SELECT zone, tech, customer_class, new_ap
        FROM new_ap_plan WHERE version_id = ?
        """,
        conn, params=(version_id,),
    )
    conn.close()
    return {"base": base, "ib": ib, "plan": plan}


def get_inputs():
    """Reads the newest database version once and keeps it in memory, so slider changes are fast."""
    if not _inputs:
        _inputs.update(load_from_db())
    return _inputs


def allocate_new_ap(df, plan, total_machines):
    """Spreads New AP by zone, technology and class across IBMs,
    in proportion to each IBM's 2026 installed base in that group."""
    plan_total = plan["new_ap"].sum()
    group_ib = df.groupby(["zone", "tech", "customer_class"])["ib_2026"].transform("sum")
    share = (df["ib_2026"] / group_ib).where(group_ib > 0, 0)
    group_plan = (
        df[["zone", "tech", "customer_class"]]
        .merge(plan, on=["zone", "tech", "customer_class"], how="left")["new_ap"]
        .fillna(0)
    )
    return share.to_numpy() * group_plan.to_numpy() * (total_machines / plan_total)


def run_engine(drivers=None):
    """Applies the drivers to every row and returns the 2027 projection by row."""
    d = {**PLAN_DEFAULTS, **(drivers or {})}
    inputs = get_inputs()

    df = inputs["base"].merge(
        inputs["ib"], on=["ibm", "zone", "tech", "customer_class"], how="left"
    )
    df[["ib_2025", "ib_2026"]] = df[["ib_2025", "ib_2026"]].fillna(0)

    h = df["base"]
    supplies_share = (df["Supplies"] / h).where(h > 0, 0)

    df["loss"] = h * d["retention_loss"]
    df["retained"] = h - df["loss"]
    df["regain_rev"] = df["loss"] * d["regain"]
    df["price_rev"] = (df["retained"] + df["regain_rev"]) * supplies_share * d["price"]

    if d["new_ap_machines"] is None:
        df["new_printers"] = (df["ib_2026"] - df["ib_2025"]).clip(lower=0) * d["new_ap_adj"]
    else:
        df["new_printers"] = allocate_new_ap(df, inputs["plan"], d["new_ap_machines"])

    rev_per_printer = (h / df["ib_2026"]).where(df["ib_2026"] > 0, 0)
    df["new_ap_rev"] = df["new_printers"] * rev_per_printer * d["ramp"]

    df["proj_2027"] = df["retained"] + df["regain_rev"] + df["price_rev"] + df["new_ap_rev"]
    return df


def new_ap_check(df, total_machines):
    """Compares planned New AP with the machines placed, by zone, technology and class.
    Machines are 'not placed' when their group has no installed base in the same zone, technology and class."""
    plan = get_inputs()["plan"]
    scale = total_machines / plan["new_ap"].sum()

    out = plan[["zone", "tech", "customer_class"]].copy()
    out["planned"] = plan["new_ap"].to_numpy() * scale

    placed = (
        df.groupby(["zone", "tech", "customer_class"], as_index=False)["new_printers"]
        .sum()
        .rename(columns={"new_printers": "placed"})
    )
    out = out.merge(placed, on=["zone", "tech", "customer_class"], how="left")
    out["placed"] = out["placed"].fillna(0)
    out["unplaced"] = out["planned"] - out["placed"]
    return out


def summarise(df, target_growth=PLAN_DEFAULTS["target_growth"]):
    base = df["base"].sum()
    proj = df["proj_2027"].sum()
    target = base * (1 + target_growth)
    return {
        "base": base,
        "retention_loss": -df["loss"].sum(),
        "regain": df["regain_rev"].sum(),
        "price": df["price_rev"].sum(),
        "new_ap": df["new_ap_rev"].sum(),
        "new_printers": df["new_printers"].sum(),
        "proj_2027": proj,
        "growth": proj / base - 1,
        "target": target,
        "gap": target - proj,
    }


if __name__ == "__main__":
    df = run_engine(EXCEL_CHECK)
    s = summarise(df)
    print(f"Base 2026:        {s['base']:8.2f}   (Excel 304.83)")
    print(f"2027 projection:  {s['proj_2027']:8.2f}   (Excel 313.43)")
    print("\nStimulator plan (dashboard starting point):")
    s_plan = run_engine()
    s_summary = summarise(s_plan)
    print(f"2027 projection:  {s_summary['proj_2027']:8.2f}")
    print(f"Growth:           {s_summary['growth']:8.2%}")
    print(f"Gap to 13% target:{s_summary['gap']:8.2f}")
    check = new_ap_check(s_plan, PLAN_DEFAULTS["new_ap_machines"])
    print(f"Not placed:       {check['unplaced'].sum():8.0f} machines (expected about 208)")