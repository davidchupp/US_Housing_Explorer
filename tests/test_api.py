import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from housing_explorer.api import create_app  # noqa: E402


@pytest.fixture
def client(sample_path) -> TestClient:
    return TestClient(create_app(sample_path))


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "sales": 9}


def test_overview(client):
    data = client.get("/overview").json()
    assert data["sales"] == 9
    assert data["cleaning"]["rows_in"] == 14


def test_zips_and_min_sales(client):
    assert [z["zip_code"] for z in client.get("/zips").json()] == ["78704", "78701", "78705"]
    assert client.get("/zips", params={"min_sales": 0}).status_code == 422


def test_zip_detail_and_404(client):
    assert client.get("/zips/78705").json()["sales"] == 3
    assert client.get("/zips/99999").status_code == 404


def test_monthly_trend(client):
    months = client.get("/trends/monthly", params={"zip_code": "78704"}).json()
    assert [m["month"] for m in months] == ["2025-04", "2025-05"]


def test_sales_search(client):
    data = client.get(
        "/sales", params={"zip_code": "78704", "sort": "-sale_price", "limit": 1}
    ).json()
    assert data["total"] == 3
    assert data["items"][0]["sale_price"] == 520_000


def test_sales_validation(client):
    assert client.get("/sales", params={"sort": "bedrooms"}).status_code == 422
    assert client.get("/sales", params={"limit": 0}).status_code == 422
    bad_range = client.get("/sales", params={"min_price": 500_000, "max_price": 100_000})
    assert bad_range.status_code == 422


def test_nearby_route_is_not_treated_as_sale_id(client):
    results = client.get("/sales/nearby", params={"lat": 30.2672, "lon": -97.7431}).json()
    assert results[0]["sale_id"] == "1001"
    assert client.get("/sales/nearby", params={"lat": 95, "lon": 0}).status_code == 422


def test_sale_by_id(client):
    assert client.get("/sales/1001").json()["sale_price"] == 415_000
    assert client.get("/sales/0000").status_code == 404
