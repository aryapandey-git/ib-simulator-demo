import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_db import DB_PATH, create_tables  # noqa: E402
from engine import load_from_excel  # noqa: E402
from load_data import VALID_CLASS, VALID_TECH, ZONES  # noqa: E402

TOLERANCE = 0.02  # a total may move by at most 2% from the last saved version
ALLOWED_TECH = list(VALID_TECH) + ["OTHER"]
ALLOWED_CLASS = list(VALID_CLASS) + ["Unclassified", "New"]
ALLOWED_ZONE = list(ZONES)


def last_totals(conn):
    """Totals of the newest saved version, or None if the database is empty."""
    row = conn.execute("SELECT MAX(version_id) FROM revenue_base").fetchone()
    if row[0] is None:
        return None
    v = row[0]
    return {
        "version_id": v,
        "base": conn.execute(
            "SELECT SUM(base_cr) FROM revenue_base WHERE version_id = ?", (v,)).fetchone()[0],
        "ib": conn.execute(
            "SELECT SUM(ib_2026) FROM installed_base WHERE version_id = ?", (v,)).fetchone()[0],
        "plan": conn.execute(
            "SELECT SUM(new_ap) FROM new_ap_plan WHERE version_id = ?", (v,)).fetchone()[0],
    }


def check_unknown_values(name, frame):
    """Flags rows whose zone, technology or customer class is not on the agreed list."""
    issues = []
    rules = [
        ("zone", ALLOWED_ZONE, "zone"),
        ("tech", ALLOWED_TECH, "technology"),
        ("customer_class", ALLOWED_CLASS, "customer class"),
    ]
    for col, allowed, label in rules:
        if col not in frame.columns:
            continue
        bad = frame[~frame[col].isin(allowed)]
        if not bad.empty:
            examples = bad[col].astype(str).value_counts().head(5).to_dict()
            issues.append(f"{name}: {len(bad)} rows with unknown {label}: {examples}")
    return issues


def check_ibm_zones(base):
    """Each IB manager should belong to one zone only."""
    zones_per_ibm = base.groupby("ibm")["zone"].nunique()
    return [
        f"IB manager in more than one zone: {ibm}"
        for ibm in zones_per_ibm[zones_per_ibm > 1].index
    ]


def check_totals(new, last):
    """Flags any total that moved more than the tolerance since the last saved version."""
    if last is None:
        return []
    issues = []
    labels = {"base": "2026 base", "ib": "2026 installed machines", "plan": "planned New AP"}
    for key, label in labels.items():
        old = last[key]
        if old is None or old == 0:
            continue
        change = (new[key] - old) / old
        if abs(change) > TOLERANCE:
            issues.append(
                f"{label} moved {change:+.1%} (was {old:,.2f}, now {new[key]:,.2f})"
            )
    return issues


def refresh(note="", force=False):
    """Reads the Excel files, runs the checks, and saves a new version only if the checks pass."""
    create_tables()
    inputs = load_from_excel()
    base = inputs["base"]
    ib = inputs["ib"]
    plan = inputs["plan"]

    conn = sqlite3.connect(DB_PATH)
    last = last_totals(conn)
    new = {
        "base": base["base"].sum(),
        "ib": ib["ib_2026"].sum(),
        "plan": plan["new_ap"].sum(),
    }

    issues = (
        check_unknown_values("revenue", base)
        + check_unknown_values("installed base", ib)
        + check_unknown_values("New AP plan", plan)
        + check_ibm_zones(base)
        + check_totals(new, last)
    )

    print("Checks")
    print(f"  2026 base:              {new['base']:,.2f} Cr")
    print(f"  2026 installed machines:{new['ib']:,.0f}")
    print(f"  Planned New AP:         {new['plan']:,.0f}")
    if issues:
        print("  Issues found:")
        for line in issues:
            print(f"   - {line}")
    else:
        print("  No issues found")

    if issues and not force:
        conn.close()
        print("\nNOT SAVED. Fix the issues above and run again.")
        print("To save anyway, run: python -X utf8 src\\refresh_db.py --force")
        return None

    status = "saved with issues (forced)" if issues else "passed checks"
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO versions (loaded_at, note) VALUES (?, ?)",
        (datetime.now().isoformat(timespec="seconds"), f"{note} ({status})"),
    )
    version_id = cur.lastrowid

    revenue = (
        base.rename(columns={
            "Supplies": "supplies_cr",
            "Parts": "parts_cr",
            "Service": "service_cr",
            "base": "base_cr",
        })[["ibm", "zone", "tech", "customer_class",
            "supplies_cr", "parts_cr", "service_cr", "base_cr"]]
        .assign(version_id=version_id)
    )
    installed = (
        ib[["ibm", "zone", "tech", "customer_class", "ib_2025", "ib_2026"]]
        .assign(version_id=version_id)
    )
    new_ap = (
        plan[["zone", "tech", "customer_class", "new_ap"]]
        .assign(version_id=version_id)
    )
    master = base[["ibm", "zone"]].drop_duplicates("ibm").sort_values("ibm")

    revenue.to_sql("revenue_base", conn, if_exists="append", index=False)
    installed.to_sql("installed_base", conn, if_exists="append", index=False)
    new_ap.to_sql("new_ap_plan", conn, if_exists="append", index=False)
    conn.execute("DELETE FROM ibm_master")
    master.to_sql("ibm_master", conn, if_exists="append", index=False)
    conn.commit()
    conn.close()

    print(f"\nSaved as version {version_id} ({status})")
    print(f"  IB managers in master list: {len(master)}")
    return version_id


if __name__ == "__main__":
    refresh(note="refresh from Excel files", force="--force" in sys.argv)