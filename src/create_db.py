import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REAL_DB = ROOT / "data" / "simulator.db"
DEMO_DB = ROOT / "data" / "demo.db"

# Use the real database when it exists on this computer.
# On Streamlit Cloud the real database is not uploaded, so the demo file is used.
DB_PATH = REAL_DB if REAL_DB.exists() else DEMO_DB
IS_DEMO = DB_PATH == DEMO_DB
DB_PATH.parent.mkdir(exist_ok=True)

# Each statement builds one table. "IF NOT EXISTS" means running this twice is safe.
TABLES = [
    """
    CREATE TABLE IF NOT EXISTS versions (
        version_id INTEGER PRIMARY KEY AUTOINCREMENT,
        loaded_at TEXT NOT NULL,
        note TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS ibm_master (
        ibm TEXT PRIMARY KEY,
        zone TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS revenue_base (
        version_id INTEGER NOT NULL,
        ibm TEXT NOT NULL,
        zone TEXT NOT NULL,
        tech TEXT NOT NULL,
        customer_class TEXT NOT NULL,
        supplies_cr REAL NOT NULL DEFAULT 0,
        parts_cr REAL NOT NULL DEFAULT 0,
        service_cr REAL NOT NULL DEFAULT 0,
        base_cr REAL NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS installed_base (
        version_id INTEGER NOT NULL,
        ibm TEXT NOT NULL,
        zone TEXT NOT NULL,
        tech TEXT NOT NULL,
        customer_class TEXT NOT NULL,
        ib_2025 REAL NOT NULL DEFAULT 0,
        ib_2026 REAL NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS new_ap_plan (
        version_id INTEGER NOT NULL,
        zone TEXT NOT NULL,
        tech TEXT NOT NULL,
        customer_class TEXT NOT NULL,
        new_ap REAL NOT NULL DEFAULT 0
    )
    """,
]


def create_tables():
    if IS_DEMO:
        raise RuntimeError(
            "The real database is missing, so the refresh is stopped to protect the demo data."
        )
    conn = sqlite3.connect(DB_PATH)
    for statement in TABLES:
        conn.execute(statement)
    conn.commit()
    names = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()
    conn.close()
    print("Tables in database:", [name for name, in names])


if __name__ == "__main__":
    create_tables()