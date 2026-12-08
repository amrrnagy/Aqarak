import sys; import pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "ui"))
from decimal import Decimal
import pandas as pd, logic

def test_payment_interest_free():
    assert logic.monthly_payment(1_200_000, 10, 5, 0) == Decimal("18000.00")

def test_payment_with_rate():
    # 100,000 principal, 12 months, 12% -> known annuity 8884.88
    assert logic.monthly_payment(100_000, 0, 1, 12) == Decimal("8884.88")

def test_roi():
    r = logic.roi_estimate(1_000_000, 5_000, 10, 2)
    assert r["gross_yield_pct"] == Decimal("6.00")
    assert r["future_value"] == Decimal("1210000.00")
    assert r["total_gain"] == Decimal("330000.00")
    assert r["total_return_pct"] == Decimal("33.00")

def test_normalize_and_flags():
    df = pd.DataFrame({"ID":["R1","DM-1"],"Neighborhood":["A","A"],"Property_Type":["Villa","Villa"],
        "Price_EGP":[1e7, 2e7],"Size_sqm":[200,400],"Bedrooms":[3,5],"City":["Cairo","Cairo"]})
    n = logic.normalize(df)
    assert list(n["synthetic"]) == [False, True]
    assert n.loc[0,"ppsqm"] == 50000 and n.loc[0,"area"] == "A"
    assert len(logic.real_only(n)) == 1
    assert len(logic.similar(n, n.iloc[0])) == 1


def test_map_frame_counts_real_and_demo_but_median_from_real():
    df = logic.normalize(pd.DataFrame({
        "id": ["R1", "R2", "DM-1", "R3"], "neighborhood": ["A", "A", "A", "Z"], "city": ["Cairo"] * 4,
        "property_type": ["Villa"] * 4, "price_egp": [10e6, 20e6, 99e6, 5e6], "size_sqm": [100, 100, 100, 50]}))
    ref = pd.DataFrame({"area": ["A"], "name_ar": ["ا"], "lat": [30.0], "lon": [31.0], "coords_note": [""]})
    mf, missing = logic.map_frame(df, ref)
    assert list(mf["area"]) == ["A"] and mf.loc[0, "n"] == 3 and missing == 1
    assert mf.loc[0, "ppsqm"] == 150000          # median of 100000 and 200000, demo row ignored
    assert logic.map_frame(df, pd.DataFrame())[0].empty


def test_page_path_works_with_or_without_number_prefix(tmp_path):
    (tmp_path / "1_Browse.py").write_text("")
    (tmp_path / "Chat.py").write_text("")
    assert logic.page_path("Browse", tmp_path) == "pages/1_Browse.py"
    assert logic.page_path("chat", tmp_path) == "pages/Chat.py"
    try:
        logic.page_path("Nope", tmp_path)
        assert False
    except FileNotFoundError:
        pass