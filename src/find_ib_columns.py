import warnings
warnings.filterwarnings("ignore")

from pathlib import Path
import pandas as pd

CHURN_FILE = Path("data/raw/7_Dec_Churn_Analysis_Dashboard_PT.xlsm")

df = pd.read_excel(CHURN_FILE, sheet_name="Calculation ", header=3, nrows=0)

print("Columns mentioning install base or 2025/2026:\n")
for i, col in enumerate(df.columns):
    name = str(col)
    if "nstall" in name or name.startswith("2025") or name.startswith("2026"):
        print(f"  {i:3}: {name}")