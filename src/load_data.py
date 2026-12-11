import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")

BRIDGE_FILE = Path("data/raw/2027 Growth Bridge- REV01 - NOV26.xlsx")
CHURN_FILE = Path("data/raw/7_Dec_Churn_Analysis_Dashboard_PT.xlsm")
STIM_FILE = Path("data/raw/2027 Revenue Stimulator.xlsx")

VALID_TECH = {"CIJ", "TTO", "TIJ", "LCM", "LPA", "LASER", "BX"}
VALID_CLASS = {"XL", "L", "M", "S"}
ZONES = ["EAST", "NORTH", "SOUTH", "WEST"]

# In the consolidated file, some zone cells show a zone head's name instead of the zone.
OWNER_TO_ZONE = {
    "Anil Bijlwan": "EAST",
    "Nitin Gupta": "NORTH",
    "Suresh Shankaran": "SOUTH",
    "Rohit Kumar": "WEST",
    "Vikram Rathore": "NORTH",
}

INR_PER_CRORE = 1e7


def normalise_zone(value):
    text = str(value).strip()
    if text.upper() in ZONES:
        return text.upper()
    return OWNER_TO_ZONE.get(text, "UNMAPPED")


def normalise_ibm(value):
    # Upper-case so names match regardless of capitalisation, as Excel lookups do.
    return str(value).strip().upper()


def normalise_tech(value):
    text = str(value).strip().upper()
    return text if text in VALID_TECH else "OTHER"


def normalise_class(value):
    text = str(value).strip().upper()
    return text if text in VALID_CLASS else "Unclassified"


def normalise_new_class(value):
    text = str(value).strip().upper()
    if text == "NEW":
        return "New"
    return text if text in VALID_CLASS else "Unclassified"


def load_bridge_revenue():
    """2026 revenue estimate by zone, IBM, site, technology and category, in Rs crore."""
    frames = []
    for category in ["Supplies", "Parts", "Service"]:
        df = pd.read_excel(BRIDGE_FILE, sheet_name=category, header=1)
        df.columns = [str(c).strip() for c in df.columns]
        df = df[["Zone", "IBM Name", "Site Number", "Technology", "2026 Revenue Estimate"]].copy()
        df.columns = ["zone_raw", "ibm", "site_raw", "tech_raw", "rev_inr"]
        df["category"] = category
        frames.append(df)

    data = pd.concat(frames, ignore_index=True)
    data["zone"] = data["zone_raw"].map(normalise_zone)
    data["tech"] = data["tech_raw"].map(normalise_tech)
    data["ibm"] = data["ibm"].map(normalise_ibm)
    data["site"] = pd.to_numeric(data["site_raw"], errors="coerce").astype("Int64")
    data["rev_cr"] = pd.to_numeric(data["rev_inr"], errors="coerce").fillna(0) / INR_PER_CRORE

    data = data[data["ibm"].ne("NAN") & data["rev_cr"].ne(0)]
    return data[["zone", "ibm", "site", "tech", "category", "rev_cr"]].reset_index(drop=True)


def load_site_classes():
    """Customer class for each ship-to site, from the churn workbook."""
    df = pd.read_excel(CHURN_FILE, sheet_name="Calculation ", header=3, usecols=[0, 2, 3, 4, 5])
    df.columns = ["site", "tech", "customer_class", "ibm", "zone"]
    return df


def add_customer_class(bridge):
    """Adds customer_class to each revenue row. Sites with no match become 'Unclassified'."""
    sites = load_site_classes()
    sites["site"] = pd.to_numeric(sites["site"], errors="coerce").astype("Int64")
    sites = sites.dropna(subset=["site"]).drop_duplicates(subset="site")[["site", "customer_class"]]

    merged = bridge.merge(sites, on="site", how="left")
    merged["customer_class"] = merged["customer_class"].map(normalise_class)
    return merged


def load_installed_base():
    """Installed machines for 2025 and 2026, by IBM, zone, technology and customer class.
    Rows with a technology outside the valid list are left out, as in the Excel model."""
    df = pd.read_excel(CHURN_FILE, sheet_name="Calculation ", header=3)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={
        "IBM Name": "ibm",
        "Zone": "zone_raw",
        "Technology": "tech_raw",
        "2026 Customer Classs": "class_raw",
        "Install base 2025": "ib_2025",
        "Install base": "ib_2026",
    })
    df = df[["ibm", "zone_raw", "tech_raw", "class_raw", "ib_2025", "ib_2026"]].copy()

    df["ibm"] = df["ibm"].map(normalise_ibm)
    df["zone"] = df["zone_raw"].map(normalise_zone)
    df["tech"] = df["tech_raw"].map(normalise_tech)
    df = df[df["tech"].ne("OTHER")]
    df["customer_class"] = df["class_raw"].map(normalise_class)
    df["ib_2025"] = pd.to_numeric(df["ib_2025"], errors="coerce").fillna(0)
    df["ib_2026"] = pd.to_numeric(df["ib_2026"], errors="coerce").fillna(0)

    return (
        df.groupby(["ibm", "zone", "tech", "customer_class"], as_index=False)[["ib_2025", "ib_2026"]]
        .sum()
    )


def load_new_ap():
    """2026 new installs by zone, technology and class, from the Stimulator. Grand Total row skipped."""
    df = pd.read_excel(STIM_FILE, sheet_name="Zone wise install base", header=3)
    year_col = [c for c in df.columns if str(c).strip() in ("2026", "2026.0")][0]
    df = df[["Zone", "Product Type", "2026 Customer Class", year_col]].copy()
    df.columns = ["zone_raw", "tech_raw", "class_raw", "new_ap"]

    df = df[df["zone_raw"].notna() & df["zone_raw"].astype(str).str.strip().ne("Grand Total")]
    df["zone"] = df["zone_raw"].map(normalise_zone)
    df["tech"] = df["tech_raw"].map(normalise_tech)
    df["customer_class"] = df["class_raw"].map(normalise_new_class)
    df["new_ap"] = pd.to_numeric(df["new_ap"], errors="coerce").fillna(0)

    return (
        df.groupby(["zone", "tech", "customer_class"], as_index=False)["new_ap"]
        .sum()
    )


if __name__ == "__main__":
    bridge = add_customer_class(load_bridge_revenue())
    total = bridge["rev_cr"].sum()

    print("Rows:", len(bridge))
    print("Total 2026 base (Rs crore):", round(total, 2))

    by_class = bridge.groupby("customer_class")["rev_cr"].sum()
    print("\nBy customer class (Rs crore):")
    print(by_class.round(2))

    new_ap = load_new_ap()
    print("\nNew AP 2026, Stimulator (machines):", round(new_ap["new_ap"].sum()))
    print("By zone:")
    print(new_ap.groupby("zone")["new_ap"].sum().round(0))
    print("\nNew AP by class:")
    print(new_ap.groupby("customer_class")["new_ap"].sum().round(0))

    ib = load_installed_base()
    print("\nCross-check, churn workbook proxy (machines):",
          round((ib["ib_2026"] - ib["ib_2025"]).clip(lower=0).sum()))