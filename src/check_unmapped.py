import warnings
warnings.filterwarnings("ignore")

import pandas as pd
from load_data import BRIDGE_FILE, normalise_zone

for category in ["Supplies", "Parts", "Service"]:
    df = pd.read_excel(BRIDGE_FILE, sheet_name=category, header=1)
    df.columns = [str(c).strip() for c in df.columns]
    df = df[["Zone", "IBM Name", "2026 Revenue Estimate"]].copy()
    df["zone_mapped"] = df["Zone"].map(normalise_zone)
    bad = df[df["zone_mapped"] == "UNMAPPED"]
    print(f"\n{category}: {len(bad)} unmapped rows")
    print(bad["Zone"].value_counts(dropna=False).head(10))