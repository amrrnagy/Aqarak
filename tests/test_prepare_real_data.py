"""Tests for the real-data preparation script, using small synthetic tables."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import prepare_real_data as prep  # noqa: E402


def _property(pid, **overrides):
    row = {
        "Property_ID": pid, "City_ID": 1, "Neighborhood_ID": 1, "Project_ID": float("nan"),
        "Property_Type": "Apartment", "Listing_Purpose": "Sale", "Listing_Status": "Active",
        "Source_Platform": "Bayut", "Bayut_URL": f"https://example.test/{pid}",
        "Size_Sqm": 100, "Bedrooms": 2, "Bathrooms": 1, "Floor_No": float("nan"),
        "Is_Furnished": 0, "Has_Parking": 1, "Has_Pool": 0, "Has_Gym": 0, "Has_Security": 0,
        "Has_Elevator": 0, "Has_Balcony": 0, "Has_Central_AC": 0, "Price_EGP": 5_000_000,
        "Price_Per_Sqm": 50_000.0, "Down_Payment_EGP": float("nan"),
        "Completion_Status": "Ready", "Ownership_Type": "Resale", "Rent_Period": None,
        "Monthly_Rent_EGP": float("nan"), "Listing_Date": pd.Timestamp("2026-02-01"),
    }
    row.update(overrides)
    return row


@pytest.fixture()
def tables():
    properties = pd.DataFrame(
        [
            _property(1),
            _property(2, Price_EGP=9_000_000, Down_Payment_EGP=900_000.0, Project_ID=1.0),
            _property(3, Listing_Status="Sold"),  # simulated status: must be dropped
            _property(4, Price_EGP=360_000_000, Size_Sqm=36_000),  # impossible size
            _property(5, Bedrooms=77),  # impossible bedroom count
            _property(6, Price_EGP=500_000, Size_Sqm=100),  # 5,000 per sqm lower bound ok
            _property(7, Listing_Purpose="Rent", Rent_Period="Monthly", Price_EGP=30_000),
            _property(8, Listing_Purpose="Rent", Rent_Period="Daily", Price_EGP=3_000),
            _property(9, Listing_Purpose="Rent", Rent_Period="Monthly", Price_EGP=300),
        ]
    )
    return {
        "Cities": pd.DataFrame({"City_ID": [1], "City_Name": ["Cairo"], "Country": ["Egypt"]}),
        "Neighborhoods": pd.DataFrame(
            {"Neighborhood_ID": [1], "Neighborhood_Name": ["Maadi"], "City_ID": [1],
             "Avg_Price_Per_Sqm": [25_000], "Demand_Score": [8.5], "Is_Premium": [1]}
        ),
        "Developers": pd.DataFrame(
            {"Developer_ID": [1], "City_ID": [1], "Developer_Name": ["Acme Dev"],
             "EST_Year": [2000], "Total_Projects": [1], "Email": ["x@y.z"], "Phone": [1]}
        ),
        "Projects": pd.DataFrame(
            {"Project_ID": [1], "Developer_ID": [1], "Neighborhood_ID": [1],
             "Project_Name": ["green park"], "Launch_Year": [2022], "Total_Units": [100],
             "Delivery_Time": [pd.Timestamp("2028-06-01")], "Project_Type": ["Compound"],
             "Is_Completed": [0]}
        ),
        "Properties": properties,
    }


def test_listings_keep_only_clean_active_sales(tables):
    listings, report = prep.build_listings(tables)
    assert sorted(listings["id"]) == ["EG-00001", "EG-00002", "EG-00006"]
    assert report["removed_size_out_of_range"] == 1
    assert report["removed_too_many_bedrooms"] == 1


def test_listing_maps_project_fields_and_leaves_missing_data_empty(tables):
    listings, _ = prep.build_listings(tables)
    with_project = listings[listings["id"] == "EG-00002"].iloc[0]
    assert with_project["developer"] == "Acme Dev"
    assert with_project["delivery_date"] == "2028-06-01"
    assert with_project["down_payment_pct"] == 10.0
    plain = listings[listings["id"] == "EG-00001"].iloc[0]
    assert pd.isna(plain["developer"]) and pd.isna(plain["delivery_date"])
    assert pd.isna(plain["down_payment_pct"]) and pd.isna(plain["installment_years"])


def test_description_does_not_claim_missing_amenities(tables):
    listings, _ = prep.build_listings(tables)
    text = listings[listings["id"] == "EG-00001"].iloc[0]["description"]
    assert "parking" in text and "pool" not in text and "unfurnished" not in text.lower()
    assert "1 bathroom." in text or "1 bathroom " in text


def test_rentals_keep_only_plausible_monthly_rents(tables):
    rentals = prep.build_rentals(tables)
    assert list(rentals["id"]) == ["EG-00007"]
    assert rentals.iloc[0]["monthly_rent"] == 30_000


def test_stats_and_guides_use_dataset_numbers_only(tables):
    listings, _ = prep.build_listings(tables)
    rentals = prep.build_rentals(tables)
    stats = prep.build_neighborhood_stats(tables, listings, rentals)
    row = stats.iloc[0]
    assert row["n_sale"] == 3 and row["n_rent"] == 1 and row["median_monthly_rent"] == 30_000
    guide = next(iter(prep.render_area_guides(stats, listings).values()))
    assert "30,000 EGP per month" in guide and "Small sample" in guide


def test_developer_docs_leave_out_contact_details(tables):
    listings, _ = prep.build_listings(tables)
    doc = next(iter(prep.render_developer_docs(tables, listings).values()))
    assert "x@y.z" not in doc and "Green Park" in doc


def test_script_refuses_to_mix_with_sample_files(tmp_path):
    (tmp_path / "listings.csv").write_text("id\nX,SAMPLE listing\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        prep._refuse_if_samples_present(tmp_path)