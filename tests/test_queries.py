import pytest

from housing_explorer import queries
from housing_explorer.queries import SalesStore


@pytest.fixture
def store(sample_path) -> SalesStore:
    return SalesStore.from_csv(sample_path)


def test_overview_reports_size_dates_and_cleaning(store):
    data = queries.overview(store)
    assert data["sales"] == 9
    assert data["zip_codes"] == 3
    assert data["first_sale"] == "2025-01-14"
    assert data["last_sale"] == "2025-05-06"
    assert data["min_price"] == 298_000
    assert data["max_price"] == 520_000
    assert data["cleaning"]["rows_in"] == 14
    assert data["cleaning"]["dropped"]["duplicate"] == 1


def test_zip_summaries_are_json_friendly(store):
    rows = queries.zip_summaries(store.df, min_sales=3)
    assert [r["zip_code"] for r in rows] == ["78704", "78701", "78705"]
    assert rows[0]["median_price"] == 510_000
    assert isinstance(rows[0]["sales"], int)


def test_zip_detail_includes_monthly_trend(store):
    detail = queries.zip_detail(store.df, "78701")
    assert detail["sales"] == 3
    assert detail["min_price"] == 389_500
    assert [m["month"] for m in detail["monthly"]] == ["2025-01", "2025-02"]


def test_zip_detail_unknown_zip_returns_none(store):
    assert queries.zip_detail(store.df, "99999") is None


def test_monthly_counts_match_total(store):
    months = queries.monthly(store.df)
    assert sum(m["sales"] for m in months) == 9
    assert months[0] == {"month": "2025-01", "sales": 2, "median_price": 402_250}


def test_monthly_for_unknown_zip_is_empty(store):
    assert queries.monthly(store.df, zip_code="99999") == []


def test_search_filters_sorts_and_pages(store):
    result = queries.search_sales(store.df, zip_code="78704", sort="-sale_price", limit=2)
    assert result["total"] == 3
    assert [s["sale_price"] for s in result["items"]] == [520_000, 510_000]

    page_two = queries.search_sales(
        store.df, zip_code="78704", sort="-sale_price", limit=2, offset=2
    )
    assert [s["sale_price"] for s in page_two["items"]] == [498_000]


def test_search_price_and_bedroom_filters(store):
    result = queries.search_sales(store.df, min_price=400_000, min_bedrooms=4)
    prices = sorted(s["sale_price"] for s in result["items"])
    assert prices == [452_000, 498_000, 510_000, 520_000]


def test_search_rejects_unknown_sort(store):
    with pytest.raises(ValueError, match="sort must be one of"):
        queries.search_sales(store.df, sort="bedrooms")


def test_sale_records_use_iso_dates_and_plain_numbers(store):
    sale = queries.get_sale(store.df, "1001")
    assert sale["sale_date"] == "2025-01-14"
    assert sale["sale_price"] == 415_000
    assert sale["zip_code"] == "78701"
    assert sale["price_per_sqft"] == pytest.approx(224.32)


def test_get_sale_missing_returns_none(store):
    assert queries.get_sale(store.df, "nope") is None


def test_nearby_sales_sorted_by_distance(store):
    results = queries.nearby_sales(store.df, 30.2672, -97.7431, radius_km=1.0)
    assert results[0]["sale_id"] == "1001"
    assert results[0]["distance_km"] == 0
    distances = [r["distance_km"] for r in results]
    assert distances == sorted(distances)
    assert all(d <= 1.0 for d in distances)


def test_nearby_rejects_bad_radius(store):
    with pytest.raises(ValueError):
        queries.nearby_sales(store.df, 30.0, -97.0, radius_km=0)
