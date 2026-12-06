"""REST API over cleaned sales data.

Run it with::

    housing-explorer serve data/sample/sales_sample.csv

or directly with uvicorn::

    HOUSING_DATA=data/sample/sales_sample.csv uvicorn housing_explorer.api:create_app --factory
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query

from . import __version__, queries
from .queries import SORT_FIELDS, SalesStore

DEFAULT_DATA = Path("data/sample/sales_sample.csv")


def create_app(data_path: str | Path | None = None) -> FastAPI:
    """Build the API for one sales file.

    The file is loaded and cleaned once at startup. ``data_path`` falls back to the
    ``HOUSING_DATA`` environment variable, then to the bundled sample file.
    """
    path = Path(data_path or os.environ.get("HOUSING_DATA") or DEFAULT_DATA)
    store = SalesStore.from_csv(path)

    app = FastAPI(
        title="US Housing Explorer API",
        version=__version__,
        description="Summaries and lookups over cleaned US home-sales data.",
    )
    app.state.store = store

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, Any]:
        return {"status": "ok", "sales": len(store.df)}

    @app.get("/overview", tags=["summaries"])
    def overview() -> dict[str, Any]:
        """Dataset size, date range, price range and the cleaning report."""
        return queries.overview(store)

    @app.get("/zips", tags=["summaries"])
    def zips(
        min_sales: Annotated[int, Query(ge=1, description="Hide ZIPs with fewer sales")] = 3,
    ) -> list[dict[str, Any]]:
        """Median price and price per sqft by ZIP code, most expensive first."""
        return queries.zip_summaries(store.df, min_sales=min_sales)

    @app.get("/zips/{zip_code}", tags=["summaries"])
    def zip_detail(zip_code: str) -> dict[str, Any]:
        """Summary, price range and monthly trend for one ZIP code."""
        detail = queries.zip_detail(store.df, zip_code)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"no sales found for ZIP {zip_code}")
        return detail

    @app.get("/trends/monthly", tags=["summaries"])
    def monthly(
        zip_code: Annotated[str | None, Query(description="Limit to one ZIP code")] = None,
    ) -> list[dict[str, Any]]:
        """Sale count and median price per month."""
        return queries.monthly(store.df, zip_code=zip_code)

    @app.get("/sales", tags=["lookups"])
    def sales(
        zip_code: str | None = None,
        min_price: Annotated[float | None, Query(ge=0)] = None,
        max_price: Annotated[float | None, Query(ge=0)] = None,
        min_bedrooms: Annotated[float | None, Query(ge=0)] = None,
        sort: Annotated[
            str, Query(description=f"One of {', '.join(SORT_FIELDS)}; prefix '-' for descending")
        ] = "-sale_date",
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Search individual sales with filters, sorting and paging."""
        if min_price is not None and max_price is not None and min_price > max_price:
            raise HTTPException(status_code=422, detail="min_price is greater than max_price")
        try:
            return queries.search_sales(
                store.df,
                zip_code=zip_code,
                min_price=min_price,
                max_price=max_price,
                min_bedrooms=min_bedrooms,
                sort=sort,
                limit=limit,
                offset=offset,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/sales/nearby", tags=["lookups"])
    def nearby(
        lat: Annotated[float, Query(ge=-90, le=90)],
        lon: Annotated[float, Query(ge=-180, le=180)],
        radius_km: Annotated[float, Query(gt=0, le=100)] = 2.0,
        limit: Annotated[int, Query(ge=1, le=500)] = 20,
    ) -> list[dict[str, Any]]:
        """Sales within a radius of a point, closest first."""
        return queries.nearby_sales(store.df, lat, lon, radius_km=radius_km, limit=limit)

    @app.get("/sales/{sale_id}", tags=["lookups"])
    def sale(sale_id: str) -> dict[str, Any]:
        """One sale by its ID."""
        found = queries.get_sale(store.df, sale_id)
        if found is None:
            raise HTTPException(status_code=404, detail=f"sale {sale_id} not found")
        return found

    return app
