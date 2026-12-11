import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_data import CHURN_FILE, normalise_tech, normalise_zone  # noqa: E402

pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 200)

raw = pd.read_excel(CHURN_FILE, sheet_name="Calculation ", header=3)
raw.columns = [str(c).strip() for c in raw.columns]
raw = raw.rename(columns={
    "IBM Name": "ibm",
    "Zone": "zone_raw",
    "Technology": "tech_raw",
    "2026 Customer Classs": "class_raw",
    "Install base 2025": "ib_2025",
    "Install base": "ib_2026",
})
raw["ib_2025"] = pd.to_numeric(raw["ib_2025"], errors="coerce").fillna(0)
raw["ib_2026"] = pd.to_numeric(raw["ib_2026"], errors="coerce").fillna(0)
raw["zone_raw"] = raw["zone_raw"].fillna("(blank)")

# Apply the same rules the loader uses
raw["tech"] = raw["tech_raw"].map(normalise_tech)
raw["zone"] = raw["zone_raw"].map(normalise_zone)

laser = raw[raw["tech"] == "LASER"]

print("1. LASER rows in the churn file, by the zone text in the file")
print(
    laser.groupby(["zone_raw", "zone"], as_index=False)
    .agg(rows=("ibm", "size"), ib_2025=("ib_2025", "sum"), ib_2026=("ib_2026", "sum"))
    .to_string(index=False)
)

print("\n2. LASER installed base after mapping, by zone")
print(
    laser.groupby("zone")[["ib_2025", "ib_2026"]].sum().to_string()
)

print("\n3. Rows whose zone could not be mapped (all technologies)")
unmapped = raw[raw["zone"] == "UNMAPPED"]
print(f"Rows: {len(unmapped)}   Installed base 2026: {unmapped['ib_2026'].sum():,.0f}")
if not unmapped.empty:
    print(
        unmapped.groupby(["ibm", "zone_raw", "tech"], as_index=False)["ib_2026"]
        .sum()
        .to_string(index=False)
    )

print("\n4. LASER rows with installed base, listed in full")
print(
    laser[laser[["ib_2025", "ib_2026"]].sum(axis=1) > 0][
        ["ibm", "zone_raw", "zone", "class_raw", "ib_2025", "ib_2026"]
    ].to_string(index=False)
)