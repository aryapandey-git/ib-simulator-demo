import warnings
warnings.filterwarnings("ignore")

from engine import run_engine

df = run_engine()
out = df.groupby("ibm").agg(
    ib_2025=("ib_2025", "sum"),
    ib_2026=("ib_2026", "sum"),
    new_printers=("new_printers", "sum"),
    new_ap_rev=("new_ap_rev", "sum"),
).round(2)

print(out.to_string())
print("\nTotal new printers:", round(out["new_printers"].sum()))
print("Total New AP (Rs crore):", round(out["new_ap_rev"].sum(), 2))