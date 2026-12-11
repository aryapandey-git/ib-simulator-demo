import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from engine import run_engine, summarise, EXCEL_CHECK, PLAN_DEFAULTS  # noqa: E402
from load_data import load_new_ap  # noqa: E402

EXCEL_BASE = 304.83
EXCEL_PROJECTION = 313.43


@pytest.fixture(scope="module")
def excel_summary():
    return summarise(run_engine(EXCEL_CHECK))


def test_base_matches_excel(excel_summary):
    assert excel_summary["base"] == pytest.approx(EXCEL_BASE, abs=0.01)


def test_excel_projection_close(excel_summary):
    assert excel_summary["proj_2027"] == pytest.approx(EXCEL_PROJECTION, abs=0.5)


def test_components_add_up(excel_summary):
    s = excel_summary
    rebuilt = s["base"] + s["retention_loss"] + s["regain"] + s["price"] + s["new_ap"]
    assert rebuilt == pytest.approx(s["proj_2027"], abs=1e-6)


def test_zero_drivers_return_base():
    s = summarise(run_engine({"retention_loss": 0, "regain": 0, "price": 0, "new_ap_machines": 0}))
    assert s["proj_2027"] == pytest.approx(s["base"], abs=1e-6)


def test_higher_price_raises_projection(excel_summary):
    s = summarise(run_engine({**EXCEL_CHECK, "price": 0.05}))
    assert s["proj_2027"] > excel_summary["proj_2027"]


def test_higher_churn_lowers_projection(excel_summary):
    s = summarise(run_engine({**EXCEL_CHECK, "retention_loss": 0.08}))
    assert s["proj_2027"] < excel_summary["proj_2027"]


def test_double_new_ap_doubles_new_ap_revenue(excel_summary):
    s = summarise(run_engine({**EXCEL_CHECK, "new_ap_adj": 2.0}))
    assert s["new_ap"] == pytest.approx(2 * excel_summary["new_ap"], rel=1e-6)


def test_new_ap_scales_with_machines():
    lo = summarise(run_engine({"new_ap_machines": 1000}))
    hi = summarise(run_engine({"new_ap_machines": 2000}))
    assert hi["new_ap"] == pytest.approx(2 * lo["new_ap"], rel=1e-6)


def test_plan_new_ap_places_no_more_than_input():
    s = summarise(run_engine(PLAN_DEFAULTS))
    assert s["new_printers"] <= PLAN_DEFAULTS["new_ap_machines"] + 0.01


def test_negative_rows_are_only_small_credits():
    df = run_engine(PLAN_DEFAULTS)
    negative_total = df.loc[df["proj_2027"] < 0, "proj_2027"].sum()
    assert negative_total > -0.05  # under Rs 5 lakh in total


def test_stimulator_new_ap_total_is_3445():
    assert load_new_ap()["new_ap"].sum() == pytest.approx(3445, abs=0.5)