"""Deterministic market and developer statistics over SQLite and demo CSVs."""

import csv
import logging
import sqlite3
from pathlib import Path
from statistics import median
from typing import Any, Optional

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT / "data" / "processed" / "listings.db"
DEFAULT_DEMO_FINANCIALS = ROOT / "data" / "demo" / "developer_financials.csv"
DEFAULT_DEMO_PLANS = ROOT / "data" / "demo" / "developer_payment_plans.csv"


def _median_or_none(values: list[float]) -> Optional[float]:
    return round(float(median(values)), 2) if values else None


def market_stats(
    city: Optional[str] = None,
    area: Optional[str] = None,
    property_type: Optional[str] = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute real-listing counts, price medians, and price-per-sqm medians."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f"Listing database not found at {path}")

    clauses = ["is_synthetic = 0"]
    params: list[Any] = []
    if city and city.strip():
        clauses.append("LOWER(TRIM(city)) = LOWER(TRIM(?))")
        params.append(city)
    if area and area.strip():
        clauses.append("LOWER(TRIM(area)) = LOWER(TRIM(?))")
        params.append(area)
    if property_type and property_type.strip():
        clauses.append("LOWER(TRIM(property_type)) = LOWER(TRIM(?))")
        params.append(property_type)

    where_sql = " AND ".join(clauses)
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT area, city, property_type, price, area_sqm, bedrooms FROM listings WHERE {where_sql}",
            params,
        ).fetchall()

    prices = [float(r["price"]) for r in rows if r["price"] is not None and r["price"] > 0]
    ppsqm = [
        float(r["price"]) / float(r["area_sqm"])
        for r in rows
        if r["price"] is not None
        and r["area_sqm"] is not None
        and r["price"] > 0
        and r["area_sqm"] > 0
    ]

    by_area: dict[str, list[float]] = {}
    for r in rows:
        if r["area"] and r["price"] is not None and r["price"] > 0:
            by_area.setdefault(str(r["area"]), []).append(float(r["price"]))

    top_areas = sorted(
        (
            {
                "area": area_name,
                "listing_count": len(vals),
                "median_price_egp": _median_or_none(vals),
            }
            for area_name, vals in by_area.items()
        ),
        key=lambda item: item["listing_count"],
        reverse=True,
    )[:10]

    return {
        "data_source": "real_listings_only (is_synthetic=0)",
        "filters": {
            "city": city,
            "area": area,
            "property_type": property_type,
        },
        "real_listing_count": len(rows),
        "min_price_egp": round(min(prices), 2) if prices else None,
        "median_price_egp": _median_or_none(prices),
        "max_price_egp": round(max(prices), 2) if prices else None,
        "median_price_per_sqm_egp": _median_or_none(ppsqm),
        "top_areas_by_inventory": top_areas,
    }


def developer_stats(
    developer: Optional[str] = None,
    metric: str = "listing_count",
    top_n: int = 10,
    db_path: Path | str = DEFAULT_DB_PATH,
    financials_csv: Path | str = DEFAULT_DEMO_FINANCIALS,
) -> dict[str, Any]:
    """Return real developer scorecard plus clearly labeled synthetic demo financials."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f"Listing database not found at {path}")

    clauses = ["developer IS NOT NULL", "TRIM(developer) != ''"]
    params: list[Any] = []
    if developer and developer.strip():
        clauses.append("LOWER(TRIM(developer)) = LOWER(TRIM(?))")
        params.append(developer)

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT developer, price, area_sqm, is_synthetic FROM listings WHERE {' AND '.join(clauses)}",
            params,
        ).fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for r in rows:
        dev = str(r["developer"]).strip()
        entry = grouped.setdefault(
            dev,
            {
                "developer": dev,
                "real_listing_count": 0,
                "demo_listing_count": 0,
                "real_prices": [],
                "real_ppsqm": [],
            },
        )
        if int(r["is_synthetic"] or 0) == 1:
            entry["demo_listing_count"] += 1
        else:
            entry["real_listing_count"] += 1
            if r["price"] is not None and r["price"] > 0:
                entry["real_prices"].append(float(r["price"]))
                if r["area_sqm"] is not None and r["area_sqm"] > 0:
                    entry["real_ppsqm"].append(float(r["price"]) / float(r["area_sqm"]))

    scorecard = []
    for dev, info in grouped.items():
        scorecard.append(
            {
                "developer": dev,
                "real_listing_count": info["real_listing_count"],
                "demo_listing_count": info["demo_listing_count"],
                "real_median_price_egp": _median_or_none(info["real_prices"]),
                "real_median_price_per_sqm_egp": _median_or_none(info["real_ppsqm"]),
            }
        )

    scorecard.sort(
        key=lambda item: (item["real_listing_count"], item["demo_listing_count"]),
        reverse=True,
    )

    demo_financials: list[dict[str, Any]] = []
    fin_path = Path(financials_csv)
    if fin_path.is_file():
        with fin_path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                dev_name = (row.get("developer") or "").strip()
                if developer and developer.strip() and dev_name.lower() != developer.strip().lower():
                    continue
                demo_financials.append(
                    {
                        "developer": dev_name,
                        "year": int(row["year"]) if row.get("year") else None,
                        "revenue_egp": float(row["revenue_egp"]) if row.get("revenue_egp") else None,
                        "net_profit_egp": float(row["net_profit_egp"]) if row.get("net_profit_egp") else None,
                        "profit_margin_pct": float(row["profit_margin_pct"]) if row.get("profit_margin_pct") else None,
                        "units_delivered": int(float(row["units_delivered"])) if row.get("units_delivered") else None,
                        "is_synthetic": True,
                        "label": "demo data",
                    }
                )

    latest_year = max((d["year"] for d in demo_financials if d["year"] is not None), default=None)
    latest_demo = [d for d in demo_financials if d["year"] == latest_year] if latest_year else []
    sort_field = {
        "profit": "net_profit_egp",
        "revenue": "revenue_egp",
        "margin": "profit_margin_pct",
    }.get(metric, "net_profit_egp")
    latest_demo.sort(key=lambda d: d.get(sort_field) or 0.0, reverse=True)

    return {
        "real_developer_scorecard": scorecard[: max(1, min(top_n, 32))],
        "demo_financial_rankings": {
            "is_synthetic": True,
            "notice": "Demo data only — synthetic financial figures generated for capstone demonstration, not audited corporate earnings.",
            "year": latest_year,
            "sorted_by": sort_field,
            "rows": latest_demo[: max(1, min(top_n, 32))],
        },
    }