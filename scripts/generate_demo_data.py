#!/usr/bin/env python3
"""Generate synthetic demo data for the Aqarak capstone.

Run after scripts/prepare_real_data.py. Everything written here is SYNTHETIC:
it is flagged with is_synthetic = true and says so in its text. Real developer
names are used on purpose for the capstone; the figures attached to them are
invented and must never be presented as real company results.

Writes to <out> (default data/demo):
    listings_synthetic.csv        extra sale listings: missing developers, new property types
    developer_financials.csv      yearly revenue and net profit per developer
    developer_payment_plans.csv   installment offers per developer
    developers/*.md               one demo financials page per developer
    rankings/developer_rankings_demo.md
    README.md

The output is reproducible: the same --seed gives the same files.

Usage (from the Aqarak project root):
    python scripts/generate_demo_data.py --source data/source/Tables --real data/raw --out data/demo
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

import prepare_real_data as prep

REFERENCE_DATE = date(2026, 12, 7)
FIRST_YEAR, LAST_YEAR = 2022, 2025
MIN_LISTINGS_PER_DEVELOPER = 8
MIN_LISTINGS_PER_NEW_TYPE = 20
NEW_TYPES = ("Twin House", "Townhouse", "Duplex", "Penthouse", "Chalet")
COASTAL_CITIES = {"North Coast", "Ain Sokhna"}

# Typical unit sizes (sqm), bedroom ranges and price multipliers per property type.
TYPE_SPECS: dict[str, dict] = {
    "Apartment": {"size": (70, 260), "beds": (1, 4), "mult": 1.00, "floor": (1, 12)},
    "Studio": {"size": (30, 70), "beds": (0, 0), "mult": 0.95, "floor": (1, 12)},
    "Duplex": {"size": (180, 350), "beds": (3, 5), "mult": 1.05, "floor": (1, 8)},
    "Penthouse": {"size": (200, 450), "beds": (3, 5), "mult": 1.35, "floor": (8, 20)},
    "Villa": {"size": (250, 700), "beds": (4, 7), "mult": 1.15, "floor": None},
    "Twin House": {"size": (250, 420), "beds": (4, 5), "mult": 1.10, "floor": None},
    "Townhouse": {"size": (180, 300), "beds": (3, 4), "mult": 1.00, "floor": None},
    "Chalet": {"size": (55, 160), "beds": (1, 3), "mult": 1.10, "floor": None},
}

# How property types are mixed, depending on the kind of project.
TYPE_WEIGHTS: dict[str, dict[str, float]] = {
    "Compound": {"Apartment": 0.35, "Villa": 0.15, "Twin House": 0.15, "Townhouse": 0.15,
                 "Duplex": 0.10, "Penthouse": 0.05, "Studio": 0.05},
    "Resort": {"Chalet": 0.40, "Villa": 0.20, "Twin House": 0.15, "Apartment": 0.15,
               "Townhouse": 0.10},
    "Tower": {"Apartment": 0.70, "Studio": 0.15, "Penthouse": 0.10, "Duplex": 0.05},
    "City": {"Apartment": 0.40, "Villa": 0.20, "Twin House": 0.10, "Townhouse": 0.10,
             "Duplex": 0.10, "Penthouse": 0.05, "Studio": 0.05},
}

# Chance that an amenity is listed, by project kind.
AMENITY_CHANCE = {
    "gated": {"has_parking": 0.9, "has_security": 0.9, "has_pool": 0.4, "has_gym": 0.4,
              "has_balcony": 0.6, "has_central_ac": 0.3},
    "plain": {"has_parking": 0.6, "has_security": 0.5, "has_pool": 0.05, "has_gym": 0.05,
              "has_balcony": 0.5, "has_central_ac": 0.15},
}
AMENITY_LABELS = {
    "has_parking": "parking", "has_pool": "pool", "has_gym": "gym",
    "has_security": "security", "has_elevator": "elevator", "has_balcony": "balcony",
    "has_central_ac": "central AC",
}


@dataclass(frozen=True)
class Slot:
    """A place where a developer can have a unit: a real project, or a neighborhood."""

    developer_id: int
    developer: str
    neighborhood_id: int
    city_id: int
    project_name: Optional[str]
    project_type: Optional[str]
    delivery: Optional[pd.Timestamp]
    completed: Optional[bool]


# --------------------------------------------------------------------------- financials


def build_financials(tables: dict[str, pd.DataFrame], real_listings: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Invented yearly revenue and profit, scaled by each developer's recorded size."""
    rng = np.random.default_rng([seed, 1])
    developers = tables["Developers"].drop_duplicates("Developer_ID").sort_values("Developer_ID")
    units = tables["Projects"].groupby("Developer_ID")["Total_Units"].sum()
    global_price = float(real_listings["price"].median())
    rows = []
    for dev in developers.itertuples():
        size = 0.6 * float(dev.Total_Projects) + float(units.get(dev.Developer_ID, 0)) / 1500
        revenue = max(250.0, size * 900 * float(rng.lognormal(0, 0.2)))
        growth = float(np.clip(rng.normal(0.25, 0.07), 0.08, 0.45))
        base_margin = float(rng.uniform(0.12, 0.30))
        unit_price = global_price * float(rng.uniform(0.8, 1.3))
        for year in range(FIRST_YEAR, LAST_YEAR + 1):
            if year > FIRST_YEAR:
                revenue *= max(0.95, 1 + growth + float(rng.normal(0, 0.04)))
            margin = float(np.clip(base_margin + rng.normal(0, 0.015), 0.05, 0.40))
            revenue_m = int(round(revenue))
            profit_m = int(round(revenue * margin))
            rows.append(
                {
                    "developer_id": int(dev.Developer_ID),
                    "developer": str(dev.Developer_Name),
                    "year": year,
                    "revenue_egp_million": revenue_m,
                    "net_profit_egp_million": profit_m,
                    "net_margin_pct": round(profit_m / revenue_m * 100, 1),
                    "units_delivered": int(revenue * 1e6 / unit_price),
                    "is_synthetic": True,
                }
            )
    return pd.DataFrame(rows)


def build_payment_plans(tables: dict[str, pd.DataFrame], seed: int) -> pd.DataFrame:
    """Two invented installment offers per developer."""
    rng = np.random.default_rng([seed, 2])
    developers = tables["Developers"].drop_duplicates("Developer_ID").sort_values("Developer_ID")
    definitions = (
        ("Standard plan", [10, 15, 20], [5, 6, 7]),
        ("Extended plan", [5, 10], [8, 9, 10]),
    )
    rows = []
    for dev in developers.itertuples():
        for name, downs, years in definitions:
            rows.append(
                {
                    "plan_id": f"PL-{len(rows) + 1:03d}",
                    "developer_id": int(dev.Developer_ID),
                    "developer": str(dev.Developer_Name),
                    "plan_name": name,
                    "down_payment_pct": int(rng.choice(downs)),
                    "installment_years": int(rng.choice(years)),
                    "annual_rate_pct": int(rng.choice([0, 0, 0, 6, 8])),
                    "frequency": str(rng.choice(["Monthly", "Quarterly"])),
                    "is_synthetic": True,
                }
            )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- listings


def _build_slots(tables: dict[str, pd.DataFrame]) -> dict[int, list[Slot]]:
    """Slots per developer: their real projects, or neighborhoods of their city if none."""
    neighborhoods = tables["Neighborhoods"].drop_duplicates("Neighborhood_ID")
    projects = tables["Projects"].merge(
        neighborhoods[["Neighborhood_ID", "City_ID"]], on="Neighborhood_ID", how="left"
    )
    slots: dict[int, list[Slot]] = {}
    for dev in tables["Developers"].drop_duplicates("Developer_ID").sort_values("Developer_ID").itertuples():
        mine = projects[projects["Developer_ID"] == dev.Developer_ID].sort_values("Project_ID")
        entries = [
            Slot(
                int(dev.Developer_ID), str(dev.Developer_Name), int(p.Neighborhood_ID),
                int(p.City_ID), str(p.Project_Name).title(), str(p.Project_Type),
                pd.Timestamp(p.Delivery_Time), bool(p.Is_Completed),
            )
            for p in mine.itertuples()
        ]
        if not entries:
            pool = neighborhoods[neighborhoods["City_ID"] == dev.City_ID]
            if pool.empty:
                pool = neighborhoods
            entries = [
                Slot(int(dev.Developer_ID), str(dev.Developer_Name), int(n.Neighborhood_ID),
                     int(n.City_ID), None, None, None, None)
                for n in pool.sort_values("Neighborhood_ID").itertuples()
            ]
        slots[int(dev.Developer_ID)] = entries
    return slots


def _weights(slot: Slot, coastal_city_ids: set[int]) -> dict[str, float]:
    if slot.city_id in coastal_city_ids:
        return TYPE_WEIGHTS["Resort"]
    return TYPE_WEIGHTS.get(slot.project_type or "", TYPE_WEIGHTS["Compound"])


def _pick_type(rng: np.random.Generator, weights: dict[str, float]) -> str:
    names = list(weights)
    probabilities = np.array([weights[name] for name in names], dtype=float)
    return str(rng.choice(names, p=probabilities / probabilities.sum()))


def _title(property_type: str, bedrooms: int, area: str, city: str) -> str:
    place = f"{area}, {city}"
    if property_type == "Studio":
        return f"Studio in {place}"
    return f"{bedrooms}-bedroom {property_type.lower()} in {place}"


def _make_row(
    rng: np.random.Generator,
    slot: Slot,
    property_type: str,
    plan: pd.Series,
    context: dict,
) -> dict:
    spec = TYPE_SPECS[property_type]
    neighborhood = context["neighborhoods"].loc[slot.neighborhood_id]
    city = context["cities"][slot.city_id]
    area = str(neighborhood["Neighborhood_Name"]).strip()

    size = int(rng.integers(spec["size"][0], spec["size"][1] + 1))
    bedrooms = int(rng.integers(spec["beds"][0], spec["beds"][1] + 1))
    bathrooms = max(1, min(bedrooms, int(rng.integers(max(1, bedrooms - 1), bedrooms + 2))))
    base = context["ppsqm"].get(slot.neighborhood_id)
    if base is None or pd.isna(base):
        base = context["city_ppsqm"].get(slot.city_id, context["global_ppsqm"])
    price = float(base) * size * spec["mult"] * float(rng.lognormal(0, 0.12))
    price = max(800_000, int(round(price / 50_000)) * 50_000)

    # Delivery and completion status.
    if slot.completed is True:
        completion, delivery = "Ready", slot.delivery.date().isoformat()
    elif slot.delivery is not None and slot.delivery.date() > REFERENCE_DATE:
        completion, delivery = "Off-Plan", slot.delivery.date().isoformat()
    elif slot.project_type is not None or rng.random() < 0.7:
        completion = "Off-Plan"
        delivery = date(int(rng.integers(2027, 2031)), int(rng.integers(1, 13)), 1).isoformat()
    else:
        completion, delivery = "Ready", None

    gated = slot.project_type in ("Compound", "Resort", "City") or slot.city_id in context["coastal_ids"]
    chances = AMENITY_CHANCE["gated" if gated else "plain"]
    amenities = {key: int(rng.random() < chance) for key, chance in chances.items()}
    amenities["has_elevator"] = int(spec["floor"] is not None and rng.random() < 0.7)

    floor = None
    if spec["floor"] is not None:
        floor = int(rng.integers(spec["floor"][0], spec["floor"][1] + 1))
    furnished = int(rng.random() < 0.1)

    lead = f"{completion} primary {property_type.lower()}".capitalize()
    description = f"Demo listing (synthetic data). {lead} of {size} sqm in {area}, {city}"
    if bedrooms > 0:
        description += f", with {prep._count(bedrooms, 'bedroom')} and {prep._count(bathrooms, 'bathroom')}"
    description += "."
    if floor is not None:
        description += f" Floor {floor}."
    if furnished:
        description += " Furnished."
    listed = [AMENITY_LABELS[k] for k, v in amenities.items() if v == 1]
    if listed:
        description += " Listed amenities: " + ", ".join(listed) + "."
    if slot.project_name:
        description += f" Project: {slot.project_name}."
    description += " Price and payment plan are demo figures for this capstone, not a real offer."

    down_pct = int(plan["down_payment_pct"])
    return {
        "id": "",
        "title": _title(property_type, bedrooms, area, city),
        "area": area,
        "city": city,
        "developer": slot.developer,
        "price": price,
        "area_sqm": size,
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "delivery_date": delivery,
        "down_payment_pct": float(down_pct),
        "installment_years": float(plan["installment_years"]),
        "description": description,
        "property_type": property_type,
        "listing_purpose": "Sale",
        "listing_status": "Active",
        "completion_status": completion,
        "ownership_type": "Primary",
        "floor_no": floor,
        "is_furnished": furnished,
        **{key: amenities[key] for key in AMENITY_LABELS},
        "price_per_sqm": round(price / size),
        "down_payment_egp": round(price * down_pct / 100),
        "listing_date": REFERENCE_DATE.isoformat(),
        "project_name": slot.project_name,
        "project_type": slot.project_type,
        "neighborhood_id": slot.neighborhood_id,
        "city_id": slot.city_id,
        "demand_score": neighborhood["Demand_Score"],
        "is_premium": neighborhood["Is_Premium"],
        "bayut_url": None,
        "source_platform": "Synthetic demo",
        "is_synthetic": True,
    }


def build_synthetic_listings(
    tables: dict[str, pd.DataFrame],
    real_listings: pd.DataFrame,
    stats: pd.DataFrame,
    plans: pd.DataFrame,
    seed: int,
    min_per_developer: int = MIN_LISTINGS_PER_DEVELOPER,
    min_per_type: int = MIN_LISTINGS_PER_NEW_TYPE,
) -> pd.DataFrame:
    """Listings for developers with too few real ones, and for property types the real data lacks."""
    rng = np.random.default_rng([seed, 3])
    cities = tables["Cities"].drop_duplicates("City_ID").set_index("City_ID")["City_Name"].to_dict()
    coastal_ids = {cid for cid, name in cities.items() if name in COASTAL_CITIES}
    context = {
        "neighborhoods": tables["Neighborhoods"].drop_duplicates("Neighborhood_ID").set_index("Neighborhood_ID"),
        "cities": cities,
        "coastal_ids": coastal_ids,
        "ppsqm": stats.set_index("neighborhood_id")["median_price_per_sqm"].to_dict(),
        "city_ppsqm": real_listings.groupby("city_id")["price_per_sqm"].median().to_dict(),
        "global_ppsqm": float(real_listings["price_per_sqm"].median()),
    }
    slots = _build_slots(tables)
    plans_by_dev = {int(dev): group.reset_index(drop=True) for dev, group in plans.groupby("developer_id")}
    real_counts = real_listings["developer"].value_counts().to_dict()

    rows: list[dict] = []

    def add(slot: Slot, property_type: str) -> None:
        group = plans_by_dev[slot.developer_id]
        plan = group.iloc[int(rng.integers(0, len(group)))]
        rows.append(_make_row(rng, slot, property_type, plan, context))

    # 1. Every developer gets at least min_per_developer listings.
    for developer_id in sorted(slots):
        entries = slots[developer_id]
        need = max(0, min_per_developer - int(real_counts.get(entries[0].developer, 0)))
        for _ in range(need):
            slot = entries[int(rng.integers(0, len(entries)))]
            add(slot, _pick_type(rng, _weights(slot, coastal_ids)))

    # 2. Every property type missing from the real data gets at least min_per_type listings.
    for property_type in NEW_TYPES:
        existing = int(real_listings["property_type"].eq(property_type).sum())
        existing += sum(1 for row in rows if row["property_type"] == property_type)
        candidates = [
            slot for entries in slots.values() for slot in entries
            if property_type in _weights(slot, coastal_ids)
        ]
        for _ in range(max(0, min_per_type - existing)):
            add(candidates[int(rng.integers(0, len(candidates)))], property_type)

    frame = pd.DataFrame(rows)
    frame = frame.sort_values(["developer", "city", "area", "property_type", "price"]).reset_index(drop=True)
    frame["id"] = [f"DM-{index + 1:05d}" for index in range(len(frame))]
    frame["floor_no"] = frame["floor_no"].astype("Int64")
    return frame[prep.AQARAK_COLUMNS + prep.EXTRA_COLUMNS + ["is_synthetic"]]


# --------------------------------------------------------------------------- documents


def render_developer_docs(
    financials: pd.DataFrame, plans: pd.DataFrame, real_listings: pd.DataFrame, synthetic: pd.DataFrame
) -> dict[str, str]:
    docs: dict[str, str] = {}
    for developer_id, rows in financials.groupby("developer_id"):
        name = rows["developer"].iloc[0]
        lines = [
            f"# Developer financials (demo data): {name}",
            "",
            "These figures are SYNTHETIC demo data generated for the capstone. They are not "
            "real results of this company.",
            "",
        ]
        for row in rows.sort_values("year").itertuples():
            lines.append(
                f"- {row.year}: revenue {prep._fmt(row.revenue_egp_million)} EGP million, "
                f"net profit {prep._fmt(row.net_profit_egp_million)} EGP million "
                f"(net margin {row.net_margin_pct}%), {prep._fmt(row.units_delivered)} units delivered."
            )
        lines.append("")
        lines.append("Payment plans offered (demo data):")
        for plan in plans[plans["developer_id"] == developer_id].itertuples():
            lines.append(
                f"- {plan.plan_name}: {plan.down_payment_pct}% down payment, "
                f"{plan.installment_years} years, {plan.frequency.lower()} installments, "
                f"{plan.annual_rate_pct}% annual rate."
            )
        real_count = int((real_listings["developer"] == name).sum())
        demo_count = int((synthetic["developer"] == name).sum())
        lines.append("")
        lines.append(f"Listings in the portal: {real_count} real (Bayut) and {demo_count} demo.")
        docs[f"{prep._slug(name)}_financials_demo.md"] = "\n".join(lines) + "\n"
    return docs


def render_rankings(financials: pd.DataFrame) -> dict[str, str]:
    latest = financials[financials["year"] == LAST_YEAR].copy()
    total = financials.groupby("developer")["net_profit_egp_million"].sum()
    latest["total_profit"] = latest["developer"].map(total)
    lines = [
        f"# Developer rankings (demo data), {FIRST_YEAR} to {LAST_YEAR}",
        "",
        "SYNTHETIC demo data generated for the capstone. These are not real company results.",
        "",
        f"## Ranking by net profit in {LAST_YEAR}",
    ]
    for rank, row in enumerate(latest.sort_values("net_profit_egp_million", ascending=False).itertuples(), 1):
        lines.append(
            f"{rank}. {row.developer}: net profit {prep._fmt(row.net_profit_egp_million)} EGP million "
            f"on revenue of {prep._fmt(row.revenue_egp_million)} EGP million."
        )
    lines += ["", f"## Ranking by revenue in {LAST_YEAR}"]
    for rank, row in enumerate(latest.sort_values("revenue_egp_million", ascending=False).itertuples(), 1):
        lines.append(f"{rank}. {row.developer}: revenue {prep._fmt(row.revenue_egp_million)} EGP million.")
    lines += ["", f"## Ranking by net margin in {LAST_YEAR}"]
    for rank, row in enumerate(latest.sort_values("net_margin_pct", ascending=False).itertuples(), 1):
        lines.append(f"{rank}. {row.developer}: net margin {row.net_margin_pct}%.")
    lines += ["", f"## Ranking by total net profit, {FIRST_YEAR} to {LAST_YEAR}"]
    for rank, row in enumerate(latest.sort_values("total_profit", ascending=False).itertuples(), 1):
        lines.append(
            f"{rank}. {row.developer}: total net profit {prep._fmt(row.total_profit)} EGP million."
        )
    return {"developer_rankings_demo.md": "\n".join(lines) + "\n"}


README_TEXT = """# Demo data (synthetic)

Everything in this folder is SYNTHETIC. It was generated by scripts/generate_demo_data.py
with a fixed seed for the Aqarak capstone. Real developer names are used on purpose, but the
figures attached to them are invented and are not real company results or real offers.

- listings_synthetic.csv: extra sale listings (ids start with DM-) that give every developer
  at least 8 listings and add property types missing from the real data (twin house,
  townhouse, duplex, penthouse, chalet). Prices follow real neighborhood price levels.
- developer_financials.csv: yearly revenue and net profit per developer.
- developer_payment_plans.csv: installment offers per developer.
- developers/ and rankings/: text pages built from the tables above, indexed for search.

Every synthetic listing has is_synthetic = true. Real listings come from Bayut and live in
data/raw/.
"""


def _write_docs(directory: Path, docs: dict[str, str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob("*.md"):
        old.unlink()
    for name, text in docs.items():
        (directory / name).write_text(text, encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", type=Path, default=Path("data/source/Tables"))
    parser.add_argument("--real", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("data/demo"))
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)

    tables = prep.load_tables(args.source)
    real_listings = pd.read_csv(args.real / "listings.csv")
    stats = pd.read_csv(args.real / "neighborhood_stats.csv")

    financials = build_financials(tables, real_listings, args.seed)
    plans = build_payment_plans(tables, args.seed)
    synthetic = build_synthetic_listings(tables, real_listings, stats, plans, args.seed)

    args.out.mkdir(parents=True, exist_ok=True)
    synthetic.to_csv(args.out / "listings_synthetic.csv", index=False, encoding="utf-8")
    financials.to_csv(args.out / "developer_financials.csv", index=False, encoding="utf-8")
    plans.to_csv(args.out / "developer_payment_plans.csv", index=False, encoding="utf-8")
    _write_docs(args.out / "developers", render_developer_docs(financials, plans, real_listings, synthetic))
    _write_docs(args.out / "rankings", render_rankings(financials))
    (args.out / "README.md").write_text(README_TEXT, encoding="utf-8")

    print("Demo data report (all synthetic)")
    print(f"  synthetic_listings: {len(synthetic)}")
    print(f"  property_types: {synthetic['property_type'].value_counts().to_dict()}")
    print(f"  developers_covered: {synthetic['developer'].nunique()} of {financials['developer_id'].nunique()}")
    print(f"  financial_rows: {len(financials)}")
    print(f"  payment_plans: {len(plans)}")
    print(f"Wrote files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())