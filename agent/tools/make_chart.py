"""Deterministic Plotly chart spec builder over whitelisted real-estate columns."""

import logging
import sqlite3
from pathlib import Path
from typing import Any, Literal, Optional

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT / "data" / "processed" / "listings.db"

ChartType = Literal["histogram", "bar", "box", "scatter", "line"]
_NUMERIC_COLUMNS = {"price", "area_sqm", "bedrooms", "bathrooms", "price_per_sqm"}
_GROUP_COLUMNS = {"area", "city", "developer", "property_type", "bedrooms"}
_ALLOWED_X = _NUMERIC_COLUMNS | _GROUP_COLUMNS
_ALLOWED_Y = _NUMERIC_COLUMNS


def make_chart(
    chart_type: ChartType,
    x: str,
    y: Optional[str] = None,
    city: Optional[str] = None,
    area: Optional[str] = None,
    property_type: Optional[str] = None,
    title: Optional[str] = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Build a Plotly-compatible figure dictionary from real listings only."""
    if chart_type not in ("histogram", "bar", "box", "scatter", "line"):
        raise ValueError(f"Unsupported chart_type: {chart_type}")
    if x not in _ALLOWED_X:
        raise ValueError(f"Unsupported x column: {x}")
    if y is not None and y not in _ALLOWED_Y:
        raise ValueError(f"Unsupported y column: {y}")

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

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT area, city, developer, property_type, price, area_sqm, bedrooms, bathrooms FROM listings WHERE {' AND '.join(clauses)}",
            params,
        ).fetchall()

    records: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        if item.get("price") and item.get("area_sqm") and item["area_sqm"] > 0:
            item["price_per_sqm"] = round(float(item["price"]) / float(item["area_sqm"]), 2)
        else:
            item["price_per_sqm"] = None
        records.append(item)

    chart_title = title or f"{chart_type.title()}: {y or 'count'} by {x}"

    if chart_type == "histogram":
        vals = [r[x] for r in records if r.get(x) is not None]
        figure = {
            "data": [{"type": "histogram", "x": vals, "name": x}],
            "layout": {"title": chart_title, "xaxis": {"title": x}, "yaxis": {"title": "Count"}},
        }
        summary_count = len(vals)
    elif chart_type in ("bar", "line"):
        target_y = y or "price"
        buckets: dict[str, list[float]] = {}
        for r in records:
            xv, yv = r.get(x), r.get(target_y)
            if xv is not None and yv is not None:
                buckets.setdefault(str(xv), []).append(float(yv))
        agg = sorted(
            ((k, round(sum(v) / len(v), 2)) for k, v in buckets.items()),
            key=lambda pair: pair[1],
            reverse=True,
        )[:15]
        xs = [pair[0] for pair in agg]
        ys = [pair[1] for pair in agg]
        trace: dict[str, Any] = {"type": chart_type if chart_type == "bar" else "scatter", "x": xs, "y": ys}
        if chart_type == "line":
            trace["mode"] = "lines+markers"
        figure = {
            "data": [trace],
            "layout": {"title": chart_title, "xaxis": {"title": x}, "yaxis": {"title": f"Avg {target_y}"}},
        }
        summary_count = sum(len(v) for v in buckets.values())
    elif chart_type == "box":
        target_y = y or "price"
        xs, ys = [], []
        for r in records:
            xv, yv = r.get(x), r.get(target_y)
            if xv is not None and yv is not None:
                xs.append(str(xv))
                ys.append(float(yv))
        figure = {
            "data": [{"type": "box", "x": xs, "y": ys, "name": target_y}],
            "layout": {"title": chart_title, "xaxis": {"title": x}, "yaxis": {"title": target_y}},
        }
        summary_count = len(ys)
    else:  # scatter
        target_y = y or "price"
        xs, ys = [], []
        for r in records:
            xv, yv = r.get(x), r.get(target_y)
            if xv is not None and yv is not None:
                xs.append(float(xv))
                ys.append(float(yv))
        figure = {
            "data": [{"type": "scatter", "mode": "markers", "x": xs, "y": ys, "name": f"{x} vs {target_y}"}],
            "layout": {"title": chart_title, "xaxis": {"title": x}, "yaxis": {"title": target_y}},
        }
        summary_count = len(ys)

    return {
        "chart_spec": figure,
        "chart_type": chart_type,
        "x": x,
        "y": y,
        "data_points": summary_count,
        "data_source": "real_listings_only (is_synthetic=0)",
    }