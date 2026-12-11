import warnings
warnings.filterwarnings("ignore")

import pandas as pd
from load_data import STIM_FILE

df = pd.read_excel(STIM_FILE, sheet_name="Zone wise install base", header=3)
year_col = [c for c in df.columns if str(c).strip() in ("2026", "2026.0")][0]
df["v2026"] = pd.to_numeric(df[year_col], errors="coerce")

print("Rows in sheet:", len(df))
print("\nRows with 2026 value, zone / product / class:")
print(df.iloc[:, [0, 1, 2, -2]].to_string())
print("\nTotal by zone:")
print(df.groupby(df.columns[0])["v2026"].sum())