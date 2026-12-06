"""Read-only queries over cleaned sales data.

Every function takes a cleaned DataFrame (from ``ingest.clean_sales``) and returns
plain Python structures (dicts, lists, str, int, float, None) so the results can be
sent as JSON by the API or printed by the CLI.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .geo import haversine_km
from .ingest import CleaningReport, load_sales
from .stats import monthly_trend, summarize_by_zip

SORT_FIELDS = ("sale_date", "sale_price", "price_per_sqft", "sqft")


@dataclass
class SalesStore:
    """Cleaned sales data plus the report describing how it was cleaned."""

    df: pd.DataFrame
    report: CleaningReport
    source: str = ""

    @classmethod
    def from_csv(cls, path: str | Path) -> SalesStore:
        df, report = load_sales(path)
        return cls(df=df, report=report, source=str(path))


def _clean_value(value: Any) -> Any:
    """Convert numpy/pandas scalars to JSON-friendly Python values."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if hasattr(value, "item"):  # numpy scalar
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {col: _clean_value(val) for col, val in row.items()}
        for row in df.to_dict(orient="records")
    ]


def overview(store: SalesStore) -> dict[str, Any]:
    """Headline numbers for the whole dataset."""
    df = store.df
    has_rows = not df.empty
    return {
        "source": store.source,
        "sales": len(df),
        "zip_codes": int(df["zip_code"].nunique()) if "zip_code" in df.columns else 0,
        "first_sale": _clean_value(df["sale_date"].min()) if has_rows else None,
        "last_sale": _clean_value(df["sale_date"].max()) if has_rows else None,
        "median_price": _clean_value(df["sale_price"].median()) if has_rows else None,
        "min_price": _clean_value(df["sale_price"].min()) if has_rows else None,
        "max_price": _clean_value(df["sale_price"].max()) if has_rows else None,
        "cleaning": {
            "rows_in": store.report.rows_in,
            "rows_out": store.report.rows_out,
            "dropped": dict(sorted(store.report.dropped.items())),
        },
    }


def zip_summaries(df: pd.DataFrame, min_sales: int = 3) -> list[dict[str, Any]]:
    """Median price (and price per sqft) for each ZIP with enough sales."""
    summary = summarize_by_zip(df, min_sales=min_sales).reset_index()
    return _records(summary)


def zip_detail(df: pd.DataFrame, zip_code: str) -> dict[str, Any] | None:
    """Summary, monthly trend and price range for a single ZIP code."""
    if "zip_code" not in df.columns:
        return None
    subset = df[df["zip_code"] == zip_code]
    if subset.empty:
        return None
    summary = zip_summaries(subset, min_sales=1)[0]
    summary.update(
        {
            "min_price": _clean_value(subset["sale_price"].min()),
            "max_price": _clean_value(subset["sale_price"].max()),
            "monthly": monthly(subset),
        }
    )
    return summary


def monthly(df: pd.DataFrame, zip_code: str | None = None) -> list[dict[str, Any]]:
    """Sale count and median price per month, optionally for one ZIP code."""
    if zip_code is not None:
        df = df[df["zip_code"] == zip_code] if "zip_code" in df.columns else df.iloc[0:0]
    if df.empty:
        return []
    trend = monthly_trend(df).reset_index()
    trend["month"] = trend["sale_date"].dt.strftime("%Y-%m")
    return _records(trend[["month", "sales", "median_price"]])


def search_sales(
    df: pd.DataFrame,
    *,
    zip_code: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    min_bedrooms: float | None = None,
    sort: str = "-sale_date",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Filter, sort and page through individual sales.

    ``sort`` is a field name from ``SORT_FIELDS``; prefix it with ``-`` for descending.
    """
    field_name = sort.lstrip("-")
    if field_name not in SORT_FIELDS:
        raise ValueError(f"sort must be one of {', '.join(SORT_FIELDS)} (optionally with '-')")
    if limit < 1 or offset < 0:
        raise ValueError("limit must be >= 1 and offset >= 0")

    mask = pd.Series(True, index=df.index)
    if zip_code is not None:
        mask &= df["zip_code"] == zip_code if "zip_code" in df.columns else False
    if min_price is not None:
        mask &= df["sale_price"] >= min_price
    if max_price is not None:
        mask &= df["sale_price"] <= max_price
    if min_bedrooms is not None and "bedrooms" in df.columns:
        mask &= df["bedrooms"] >= min_bedrooms

    result = df[mask]
    if field_name in result.columns:
        result = result.sort_values(
            field_name, ascending=not sort.startswith("-"), na_position="last", kind="stable"
        )
    page = result.iloc[offset : offset + limit]
    return {"total": len(result), "limit": limit, "offset": offset, "items": _records(page)}


def get_sale(df: pd.DataFrame, sale_id: str) -> dict[str, Any] | None:
    """A single sale by its ID, or ``None`` if it isn't in the data."""
    if "sale_id" not in df.columns:
        return None
    match = df[df["sale_id"].astype("string") == str(sale_id)]
    return _records(match.head(1))[0] if not match.empty else None


def nearby_sales(
    df: pd.DataFrame, lat: float, lon: float, radius_km: float = 2.0, limit: int = 20
) -> list[dict[str, Any]]:
    """Sales within ``radius_km`` of a point, closest first, with ``distance_km``."""
    if radius_km <= 0 or limit < 1:
        raise ValueError("radius_km must be > 0 and limit must be >= 1")
    if df.empty:
        return []
    distances = haversine_km(df["latitude"], df["longitude"], lat, lon).round(3)
    result = df.assign(distance_km=distances)
    result = result[result["distance_km"] <= radius_km].sort_values("distance_km", kind="stable")
    return _records(result.head(limit))
