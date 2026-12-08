#!/usr/bin/env python3
"""Convert the Egyptian_Real_Estate_Market_Analysis tables into Aqarak data files.

Reads the xlsx tables, removes rent rows and impossible values from the sale
listings, and writes:

    <out>/listings.csv              clean active sale listings (Aqarak schema + extras)
    <out>/rentals.csv               clean monthly rentals, used for market rent figures
    <out>/neighborhood_stats.csv    medians per neighborhood
    <out>/rent_by_bedrooms.csv      median monthly rent per neighborhood and bedroom count
    <out>/area_guides/*.md          guides built only from the figures above
    <out>/developers/*.md           developer notes built only from the dataset

Nothing is estimated: a field the source does not have stays empty.

Usage (from the Aqarak project root):
    python scripts/prepare_real_data.py --source data/source/Tables --out data/raw
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

TABLES = ("Cities", "Neighborhoods", "Developers", "Projects", "Properties")

# Cleaning thresholds for sale listings.
MIN_SALE_PRICE = 300_000
PRICE_PER_SQM_RANGE = (5_000, 400_000)
SIZE_RANGE = (25, 2_000)
MAX_BEDROOMS = 10
# Cleaning threshold for monthly rentals.
MONTHLY_RENT_RANGE = (3_000, 500_000)

AMENITY_LABELS = {
    "Has_Parking": "parking",
    "Has_Pool": "pool",
    "Has_Gym": "gym",
    "Has_Security": "security",
    "Has_Elevator": "elevator",
    "Has_Balcony": "balcony",
    "Has_Central_AC": "central AC",
}

AQARAK_COLUMNS = [
    "id",
    "title",
    "area",
    "city",
    "developer",
    "price",
    "area_sqm",
    "bedrooms",
    "bathrooms",
    "delivery_date",
    "down_payment_pct",
    "installment_years",
    "description",
    "property_type",
]
EXTRA_COLUMNS = [
    "listing_purpose",
    "listing_status",
    "completion_status",
    "ownership_type",
    "floor_no",
    "is_furnished",
    "has_parking",
    "has_pool",
    "has_gym",
    "has_security",
    "has_elevator",
    "has_balcony",
    "has_central_ac",
    "price_per_sqm",
    "down_payment_egp",
    "listing_date",
    "project_name",
    "project_type",
    "neighborhood_id",
    "city_id",
    "demand_score",
    "is_premium",
    "bayut_url",
    "source_platform",
]


def load_tables(source: Path) -> dict[str, pd.DataFrame]:
    """Read the required xlsx tables from a folder."""
    tables: dict[str, pd.DataFrame] = {}
    for name in TABLES:
        path = source / f"{name}.xlsx"
        if not path.exists():
            raise FileNotFoundError(f"Missing table: {path}")
        tables[name] = pd.read_excel(path)
    return tables


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "unnamed"


def _fmt(value: float) -> str:
    return f"{int(round(value)):,}"


def _count(value: float, noun: str) -> str:
    number = int(value)
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _clean_text(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def _joined(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Join properties to neighborhood, city, project and developer names."""
    neighborhoods = tables["Neighborhoods"][
        [
            "Neighborhood_ID",
            "Neighborhood_Name",
            "Demand_Score",
            "Is_Premium",
            "Avg_Price_Per_Sqm",
        ]
    ].drop_duplicates("Neighborhood_ID")
    neighborhoods = neighborhoods.rename(
        columns={"Avg_Price_Per_Sqm": "Reference_Price_Per_Sqm"}
    )
    cities = tables["Cities"][["City_ID", "City_Name"]].drop_duplicates("City_ID")
    projects = tables["Projects"][
        ["Project_ID", "Developer_ID", "Project_Name", "Delivery_Time", "Project_Type"]
    ].drop_duplicates("Project_ID")
    developers = tables["Developers"][["Developer_ID", "Developer_Name"]].drop_duplicates(
        "Developer_ID"
    )
    data = (
        tables["Properties"]
        .merge(neighborhoods, on="Neighborhood_ID", how="left")
        .merge(cities, on="City_ID", how="left")
        .merge(projects, on="Project_ID", how="left")
        .merge(developers, on="Developer_ID", how="left")
    )
    for column in ("Neighborhood_Name", "City_Name", "Developer_Name"):
        data[column] = _clean_text(data[column])
    data["Project_Name"] = _clean_text(data["Project_Name"]).str.title()
    return data


def _title(row: pd.Series) -> str:
    place = ", ".join(
        str(value)
        for value in (row["Neighborhood_Name"], row["City_Name"])
        if pd.notna(value)
    )
    property_type = str(row["Property_Type"])
    bedrooms = int(row["Bedrooms"])
    if property_type.lower() == "studio":
        return f"Studio in {place}"
    if bedrooms == 0:
        return f"{property_type} in {place}"
    return f"{bedrooms}-bedroom {property_type.lower()} in {place}"


def _description(row: pd.Series) -> str:
    """Describe only what the source states. Missing amenity flags are not claimed absent."""
    status = row["Completion_Status"]
    ownership = row["Ownership_Type"]
    lead = " ".join(
        part
        for part in (
            str(status).lower() if pd.notna(status) else "",
            str(ownership).lower() if pd.notna(ownership) else "",
            str(row["Property_Type"]).lower(),
        )
        if part
    )
    text = (
        f"{lead.capitalize()} of {int(row['Size_Sqm'])} sqm in "
        f"{row['Neighborhood_Name']}, {row['City_Name']}"
    )
    if int(row["Bedrooms"]) > 0:
        text += (
            f", with {_count(row['Bedrooms'], 'bedroom')} and "
            f"{_count(row['Bathrooms'], 'bathroom')}"
        )
    text += "."
    if pd.notna(row["Floor_No"]):
        text += f" Floor {int(row['Floor_No'])}."
    if int(row["Is_Furnished"]) == 1:
        text += " Furnished."
    amenities = [label for column, label in AMENITY_LABELS.items() if int(row[column]) == 1]
    if amenities:
        text += " Listed amenities: " + ", ".join(amenities) + "."
    if pd.notna(row["Project_Name"]):
        text += f" Project: {row['Project_Name']}."
    listed = pd.Timestamp(row["Listing_Date"]).date().isoformat()
    text += (
        f" Asking price from a Bayut listing dated {listed}; "
        "availability and price may have changed."
    )
    return text


def build_listings(tables: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Return clean active sale listings and a report of how many rows each rule removed."""
    data = _joined(tables)
    report: dict[str, int] = {"all_properties": len(data)}
    data = data[data["Listing_Purpose"] == "Sale"]
    report["sale"] = len(data)
    data = data[data["Listing_Status"] == "Active"]
    report["sale_active"] = len(data)

    data = data.assign(price_per_sqm=data["Price_EGP"] / data["Size_Sqm"])
    rules = {
        "price_below_minimum": data["Price_EGP"] < MIN_SALE_PRICE,
        "price_per_sqm_out_of_range": ~data["price_per_sqm"].between(*PRICE_PER_SQM_RANGE),
        "size_out_of_range": ~data["Size_Sqm"].between(*SIZE_RANGE),
        "too_many_bedrooms": data["Bedrooms"] > MAX_BEDROOMS,
    }
    keep = pd.Series(True, index=data.index)
    for name, failed in rules.items():
        report[f"removed_{name}"] = int((failed & keep).sum())
        keep &= ~failed
    data = data[keep].copy()
    report["clean_sale"] = len(data)

    down_pct = data["Down_Payment_EGP"] / data["Price_EGP"] * 100
    down_pct = down_pct.where((down_pct > 0) & (down_pct <= 100)).round(1)
    delivery = pd.to_datetime(data["Delivery_Time"]).dt.strftime("%Y-%m-%d")

    out = pd.DataFrame(
        {
            "id": data["Property_ID"].map(lambda value: f"EG-{int(value):05d}"),
            "title": data.apply(_title, axis=1),
            "area": data["Neighborhood_Name"],
            "city": data["City_Name"],
            "developer": data["Developer_Name"],
            "price": data["Price_EGP"],
            "area_sqm": data["Size_Sqm"],
            "bedrooms": data["Bedrooms"],
            "bathrooms": data["Bathrooms"],
            "delivery_date": delivery,
            "down_payment_pct": down_pct,
            "installment_years": pd.NA,
            "description": data.apply(_description, axis=1),
            "property_type": data["Property_Type"],
            "listing_purpose": data["Listing_Purpose"],
            "listing_status": data["Listing_Status"],
            "completion_status": data["Completion_Status"],
            "ownership_type": data["Ownership_Type"],
            "floor_no": data["Floor_No"].astype("Int64"),
            "is_furnished": data["Is_Furnished"],
            "has_parking": data["Has_Parking"],
            "has_pool": data["Has_Pool"],
            "has_gym": data["Has_Gym"],
            "has_security": data["Has_Security"],
            "has_elevator": data["Has_Elevator"],
            "has_balcony": data["Has_Balcony"],
            "has_central_ac": data["Has_Central_AC"],
            "price_per_sqm": data["price_per_sqm"].round(0),
            "down_payment_egp": data["Down_Payment_EGP"].round(0),
            "listing_date": pd.to_datetime(data["Listing_Date"]).dt.strftime("%Y-%m-%d"),
            "project_name": data["Project_Name"],
            "project_type": data["Project_Type"],
            "neighborhood_id": data["Neighborhood_ID"],
            "city_id": data["City_ID"],
            "demand_score": data["Demand_Score"],
            "is_premium": data["Is_Premium"],
            "bayut_url": data["Bayut_URL"],
            "source_platform": data["Source_Platform"],
        }
    )
    return out[AQARAK_COLUMNS + EXTRA_COLUMNS].reset_index(drop=True), report


def build_rentals(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Monthly rentals with plausible rents. Used for market rent figures only."""
    data = _joined(tables)
    data = data[(data["Listing_Purpose"] == "Rent") & (data["Rent_Period"] == "Monthly")]
    data = data[data["Price_EGP"].between(*MONTHLY_RENT_RANGE)]
    data = data[data["Size_Sqm"].between(*SIZE_RANGE) & (data["Bedrooms"] <= MAX_BEDROOMS)]
    return pd.DataFrame(
        {
            "id": data["Property_ID"].map(lambda value: f"EG-{int(value):05d}"),
            "area": data["Neighborhood_Name"],
            "city": data["City_Name"],
            "neighborhood_id": data["Neighborhood_ID"],
            "property_type": data["Property_Type"],
            "bedrooms": data["Bedrooms"],
            "bathrooms": data["Bathrooms"],
            "area_sqm": data["Size_Sqm"],
            "monthly_rent": data["Price_EGP"],
            "is_furnished": data["Is_Furnished"],
            "listing_date": pd.to_datetime(data["Listing_Date"]).dt.strftime("%Y-%m-%d"),
            "bayut_url": data["Bayut_URL"],
        }
    ).reset_index(drop=True)


def build_neighborhood_stats(
    tables: dict[str, pd.DataFrame], listings: pd.DataFrame, rentals: pd.DataFrame
) -> pd.DataFrame:
    """Medians per neighborhood, with counts so small samples are visible."""
    neighborhoods = tables["Neighborhoods"].drop_duplicates("Neighborhood_ID")
    cities = tables["Cities"].drop_duplicates("City_ID")
    base = neighborhoods.merge(cities[["City_ID", "City_Name"]], on="City_ID", how="left")

    sale = listings.groupby("neighborhood_id").agg(
        n_sale=("id", "count"),
        median_price=("price", "median"),
        median_price_per_sqm=("price_per_sqm", "median"),
        p25_price_per_sqm=("price_per_sqm", lambda s: s.quantile(0.25)),
        p75_price_per_sqm=("price_per_sqm", lambda s: s.quantile(0.75)),
        median_area_sqm=("area_sqm", "median"),
    )
    rent = rentals.groupby("neighborhood_id").agg(
        n_rent=("id", "count"), median_monthly_rent=("monthly_rent", "median")
    )
    stats = (
        base.merge(sale, left_on="Neighborhood_ID", right_index=True, how="left")
        .merge(rent, left_on="Neighborhood_ID", right_index=True, how="left")
        .rename(
            columns={
                "Neighborhood_ID": "neighborhood_id",
                "Neighborhood_Name": "area",
                "City_Name": "city",
                "Avg_Price_Per_Sqm": "reference_price_per_sqm",
                "Demand_Score": "demand_score",
                "Is_Premium": "is_premium",
            }
        )
    )
    for column in ("n_sale", "n_rent"):
        stats[column] = stats[column].fillna(0).astype(int)
    columns = [
        "neighborhood_id",
        "area",
        "city",
        "n_sale",
        "median_price",
        "median_price_per_sqm",
        "p25_price_per_sqm",
        "p75_price_per_sqm",
        "median_area_sqm",
        "n_rent",
        "median_monthly_rent",
        "reference_price_per_sqm",
        "demand_score",
        "is_premium",
    ]
    return stats[columns].round(0).assign(demand_score=stats["demand_score"])


def build_rent_by_bedrooms(rentals: pd.DataFrame) -> pd.DataFrame:
    grouped = rentals.groupby(["neighborhood_id", "area", "city", "bedrooms"]).agg(
        n=("id", "count"), median_monthly_rent=("monthly_rent", "median")
    )
    return grouped.reset_index().round(0)


def render_area_guides(
    stats: pd.DataFrame, listings: pd.DataFrame
) -> dict[str, str]:
    """One markdown guide per neighborhood that has any sale or rent data."""
    dates = pd.to_datetime(listings["listing_date"])
    window = f"{dates.min().date().isoformat()} and {dates.max().date().isoformat()}"
    guides: dict[str, str] = {}
    for row in stats.itertuples(index=False):
        if row.n_sale == 0 and row.n_rent == 0:
            continue
        lines = [
            f"# Area Guide: {row.area}, {row.city}",
            "",
            f"Figures come from Bayut listings collected between {window}. They are "
            "asking prices, not transaction prices, and the listings may no longer be "
            "available.",
            "",
        ]
        if row.n_sale > 0:
            sample = " Small sample, so treat it with caution." if row.n_sale < 10 else ""
            lines.append(f"- Sale listings in the dataset: {row.n_sale}.{sample}")
            lines.append(f"- Median asking price: {_fmt(row.median_price)} EGP.")
            lines.append(
                f"- Median asking price per sqm: {_fmt(row.median_price_per_sqm)} EGP "
                f"(middle half of listings: {_fmt(row.p25_price_per_sqm)} to "
                f"{_fmt(row.p75_price_per_sqm)} EGP)."
            )
            lines.append(f"- Median unit size: {_fmt(row.median_area_sqm)} sqm.")
            mix = (
                listings[listings["neighborhood_id"] == row.neighborhood_id][
                    "property_type"
                ]
                .value_counts()
                .to_dict()
            )
            lines.append(
                "- Property types: " + ", ".join(f"{k} {v}" for k, v in mix.items()) + "."
            )
        else:
            lines.append("- No clean sale listings in the dataset for this area.")
        if row.n_rent > 0:
            lines.append(
                f"- Monthly rentals in the dataset: {row.n_rent}, median asking rent "
                f"{_fmt(row.median_monthly_rent)} EGP per month."
            )
        if pd.notna(row.demand_score):
            premium = "yes" if int(row.is_premium) == 1 else "no"
            lines.append(
                f"- Demand score recorded in the dataset: {row.demand_score} out of 10; "
                f"premium area flag: {premium}."
            )
        if pd.notna(row.reference_price_per_sqm):
            lines.append(
                "- Reference average price per sqm recorded in the dataset: "
                f"{_fmt(row.reference_price_per_sqm)} EGP."
            )
        guides[f"{_slug(row.city)}_{_slug(row.area)}.md"] = "\n".join(lines) + "\n"
    return guides


def render_developer_docs(
    tables: dict[str, pd.DataFrame], listings: pd.DataFrame
) -> dict[str, str]:
    """Developer notes built from dataset fields only. Contact details are left out."""
    projects = tables["Projects"].merge(
        tables["Neighborhoods"][["Neighborhood_ID", "Neighborhood_Name"]],
        on="Neighborhood_ID",
        how="left",
    )
    docs: dict[str, str] = {}
    for developer in tables["Developers"].drop_duplicates("Developer_ID").itertuples():
        mine = projects[projects["Developer_ID"] == developer.Developer_ID]
        lines = [
            f"# Developer: {developer.Developer_Name}",
            "",
            "Notes come from the project dataset and are not independently verified.",
            "",
            f"- Established: {int(developer.EST_Year)} (dataset record).",
            f"- Projects recorded in the project table: {len(mine)}.",
        ]
        for project in mine.itertuples():
            state = "completed" if int(project.Is_Completed) == 1 else "under development"
            delivery = pd.Timestamp(project.Delivery_Time).date().isoformat()
            lines.append(
                f"  - {str(project.Project_Name).title()} ({project.Project_Type}, "
                f"{project.Neighborhood_Name}): launched {int(project.Launch_Year)}, "
                f"{state}, delivery date {delivery}, {int(project.Total_Units)} units."
            )
        count = int((listings["developer"] == developer.Developer_Name).sum())
        lines.append(f"- Clean sale listings linked to this developer: {count}.")
        docs[f"{_slug(str(developer.Developer_Name))}.md"] = "\n".join(lines) + "\n"
    return docs


def _write_docs(directory: Path, docs: dict[str, str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob("*.md"):
        old.unlink()
    for name, text in docs.items():
        (directory / name).write_text(text, encoding="utf-8")


def _refuse_if_samples_present(out: Path) -> None:
    """Stop before mixing real data with the fictional sample files."""
    markers: list[Path] = []
    listings = out / "listings.csv"
    if listings.exists() and "SAMPLE listing" in listings.read_text(encoding="utf-8-sig"):
        markers.append(listings)
    for folder in ("area_guides", "developers"):
        for path in (out / folder).glob("*.md"):
            if "SAMPLE" in path.read_text(encoding="utf-8").splitlines()[0]:
                markers.append(path)
    if markers:
        raise SystemExit(
            "Sample files found in the output folder, e.g. "
            f"{markers[0]}.\nMove them out first:\n"
            "  mkdir data/sample && git mv data/raw/* data/sample/\n"
            "or pass --force to overwrite."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", type=Path, default=Path("data/source/Tables"))
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument("--force", action="store_true", help="overwrite sample files")
    args = parser.parse_args(argv)

    if not args.force:
        _refuse_if_samples_present(args.out)

    tables = load_tables(args.source)
    listings, report = build_listings(tables)
    rentals = build_rentals(tables)
    stats = build_neighborhood_stats(tables, listings, rentals)
    rent_by_bedrooms = build_rent_by_bedrooms(rentals)

    args.out.mkdir(parents=True, exist_ok=True)
    listings.to_csv(args.out / "listings.csv", index=False, encoding="utf-8")
    rentals.to_csv(args.out / "rentals.csv", index=False, encoding="utf-8")
    stats.to_csv(args.out / "neighborhood_stats.csv", index=False, encoding="utf-8")
    rent_by_bedrooms.to_csv(args.out / "rent_by_bedrooms.csv", index=False, encoding="utf-8")
    _write_docs(args.out / "area_guides", render_area_guides(stats, listings))
    _write_docs(args.out / "developers", render_developer_docs(tables, listings))

    print("Data preparation report")
    for key, value in report.items():
        print(f"  {key}: {value}")
    print(f"  rentals_kept: {len(rentals)}")
    print(f"  neighborhoods_with_data: {int(((stats.n_sale > 0) | (stats.n_rent > 0)).sum())}")
    print(f"Wrote files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())