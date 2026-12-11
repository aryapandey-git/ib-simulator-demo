import warnings
warnings.filterwarnings("ignore")

from engine import run_engine

df = run_engine()
neg = df[df["proj_2027"] < 0]

print("Rows with negative 2027 projection:", len(neg))
print("Total negative base (Rs crore):", round(df.loc[df["base"] < 0, "base"].sum(), 3))
print(neg[["ibm", "zone", "tech", "customer_class", "base", "proj_2027"]].round(3).to_string())