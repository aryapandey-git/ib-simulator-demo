import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import get_inputs  # noqa: E402

pd.set_option("display.width", 200)

inputs = get_inputs()
ib = inputs["ib"]
base = inputs["base"]
plan = inputs["plan"]

# LASER installed base by zone and customer class
laser_ib = (
    ib[ib["tech"] == "LASER"]
    .groupby(["zone", "customer_class"], as_index=False)[["ib_2025", "ib_2026"]]
    .sum()
)

# LASER 2026 revenue by zone and customer class
laser_base = (
    base[base["tech"] == "LASER"]
    .groupby(["zone", "customer_class"], as_index=False)["base"]
    .sum()
)

# LASER New AP plan by zone and customer class
laser_plan = plan[plan["tech"] == "LASER"][["zone", "customer_class", "new_ap"]]

table = (
    laser_plan
    .merge(laser_ib, on=["zone", "customer_class"], how="left")
    .merge(laser_base, on=["zone", "customer_class"], how="left")
    .fillna(0)
    .sort_values(["zone", "customer_class"])
)
table["new_ap"] = table["new_ap"].round(0).astype(int)

print("LASER: planned New AP vs installed base, by zone and customer class")
print(table.to_string(index=False))

print("\nLASER installed base by zone (all classes):")
print(
    ib[ib["tech"] == "LASER"]
    .groupby("zone")[["ib_2025", "ib_2026"]]
    .sum()
    .to_string()
)