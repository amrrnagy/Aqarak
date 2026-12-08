"""Pure data + calculator logic for the UI (no Streamlit import, so it is unit-testable)."""
from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

def page_path(name: str, pages_dir: Path = Path(__file__).resolve().parent / "pages") -> str:
    """'pages/<file>' for the page called ``name``, with or without a number prefix on the file."""
    for p in sorted(pages_dir.glob("*.py")):
        if re.sub(r"^\d+[_ -]*", "", p.stem).lower() == name.lower():
            return f"pages/{p.name}"
    raise FileNotFoundError(f"UI page '{name}' not found in {pages_dir}")


# canonical name -> possible column names in the CSV/DB/API (first match wins)
CANDIDATES = {
    "id": ["id", "listing_id"],
    "title": ["title", "name"],
    "city": ["city"],
    "area": ["neighborhood", "neighbourhood", "area", "district", "location"],
    "type": ["property_type", "type"],
    "price": ["price_egp", "price", "rent_egp", "monthly_rent", "rent"],
    "size": ["size_sqm", "area_sqm", "size_m2", "size"],
    "beds": ["bedrooms", "beds"],
    "baths": ["bathrooms", "baths"],
    "ppsqm": ["price_per_sqm", "price_per_sqm_egp"],
    "completion": ["completion_status", "delivery_status"],
    "developer": ["developer", "developer_name"],
    "down": ["down_payment_egp", "down_payment"],
    "url": ["bayut_url", "source_url", "url"],
    "date": ["listing_date", "date_listed", "listed_on"],
    "synthetic": ["is_synthetic"],
    "demand": ["demand_score"],
}
NUMERIC = ["price", "size", "beds", "baths", "ppsqm", "down", "demand"]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Rename whatever columns exist to canonical names; add missing ones as NA."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    rename: dict[str, str] = {}
    for key, cands in CANDIDATES.items():
        for c in cands:
            if c in df.columns and c not in rename:
                rename[c] = key
                break
    df = df.rename(columns=rename)
    df = df.loc[:, ~df.columns.duplicated()]
    for key in CANDIDATES:
        if key not in df.columns:
            df[key] = pd.NA
    for key in NUMERIC:
        df[key] = pd.to_numeric(df[key], errors="coerce")
    missing = df["ppsqm"].isna() & df["size"].gt(0)
    df.loc[missing, "ppsqm"] = df.loc[missing, "price"] / df.loc[missing, "size"]
    df["id"] = df["id"].astype("string").fillna(pd.Series(df.index.astype(str), index=df.index))
    syn = df["synthetic"].astype("string").str.lower().isin(["true", "1", "yes"])
    df["synthetic"] = syn | df["id"].str.startswith("DM-").fillna(False)
    return df.reset_index(drop=True)


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def load_listings(root: Path = ROOT) -> pd.DataFrame:
    frames = []
    real = _read(root / "data/raw/listings.csv")
    if not real.empty:
        frames.append(normalize(real))
    for p in sorted((root / "data/demo").glob("*listing*.csv")):
        demo = normalize(_read(p))
        demo["synthetic"] = True
        frames.append(demo)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def load_rentals(root: Path = ROOT) -> pd.DataFrame:
    df = _read(root / "data/raw/rentals.csv")
    return normalize(df) if not df.empty else df


def load_reference(root: Path = ROOT) -> pd.DataFrame:
    """Neighborhood coordinates written by scripts/build_reference_data.py (empty if not built yet)."""
    df = _read(root / "data/reference/neighborhoods.csv")
    if df.empty:
        return df
    df = df.dropna(subset=["lat", "lon"]).drop_duplicates("neighborhood")
    return df[["neighborhood", "name_ar", "lat", "lon", "coords_note"]].rename(columns={"neighborhood": "area"})


def map_frame(df: pd.DataFrame, ref: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """One row per neighborhood: listing count (all rows) and median price/sqm (real rows only).
    Returns (frame, number of neighborhoods in df that have no coordinates)."""
    if df.empty or ref.empty:
        return pd.DataFrame(columns=["area", "name_ar", "lat", "lon", "n", "ppsqm"]), 0
    n = df.groupby("area").size().rename("n")
    med = real_only(df).groupby("area")["ppsqm"].median().rename("ppsqm")
    g = pd.concat([n, med], axis=1).reset_index().merge(ref, on="area", how="left")
    no_coords = int(g["lat"].isna().sum())
    return g.dropna(subset=["lat", "lon"]).reset_index(drop=True), no_coords


def load_demo_table(name: str, root: Path = ROOT) -> pd.DataFrame:
    return _read(root / "data/demo" / name)


def real_only(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df["synthetic"]] if len(df) else df


def median_rent(rentals: pd.DataFrame, area, beds) -> float | None:
    if rentals.empty or pd.isna(area):
        return None
    sub = rentals[rentals["area"] == area]
    if pd.notna(beds) and (sub["beds"] == beds).any():
        sub = sub[sub["beds"] == beds]
    v = sub["price"].median()
    return None if pd.isna(v) else float(v)


def similar(df: pd.DataFrame, row: pd.Series, n: int = 4) -> pd.DataFrame:
    pool = df[df["id"] != row["id"]]
    same = pool[(pool["area"] == row["area"]) & (pool["type"] == row["type"])]
    if len(same) < n:
        same = pd.concat([same, pool[pool["city"] == row["city"]]]).drop_duplicates("id")
    if pd.isna(row["price"]):
        return same.head(n)
    return same.assign(_d=(same["price"] - row["price"]).abs()).sort_values("_d").head(n).drop(columns="_d")


# ---- deterministic calculators (Decimal, never the LLM) -------------------------------
_CENT = Decimal("0.01")


def _d(x) -> Decimal:
    return Decimal(str(x))


def monthly_payment(price, down_pct, years, annual_rate_pct) -> Decimal:
    """Level monthly instalment. annual_rate_pct = 0 means interest-free."""
    principal = _d(price) * (1 - _d(down_pct) / 100)
    n = int(_d(years) * 12)
    if n <= 0:
        raise ValueError("years must be positive")
    r = _d(annual_rate_pct) / 100 / 12
    m = principal / n if r == 0 else principal * r / (1 - (1 + r) ** -n)
    return m.quantize(_CENT, ROUND_HALF_UP)


def roi_estimate(price, monthly_rent, appreciation_pct, years) -> dict[str, Decimal]:
    p, g, y = _d(price), _d(appreciation_pct) / 100, int(years)
    if p <= 0 or y <= 0:
        raise ValueError("price and horizon must be positive")
    rent_total = _d(monthly_rent) * 12 * y
    value = p * (1 + g) ** y
    gain = value - p + rent_total
    q = lambda v: v.quantize(_CENT, ROUND_HALF_UP)
    return {
        "gross_yield_pct": q(_d(monthly_rent) * 12 / p * 100),
        "future_value": q(value),
        "rent_total": q(rent_total),
        "total_gain": q(gain),
        "total_return_pct": q(gain / p * 100),
    }


def fmt_money(x, unit: str = "EGP") -> str:
    return "—" if x is None or pd.isna(x) else f"{float(x):,.0f} {unit}"