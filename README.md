# US_Housing_Explorer

Explore and estimate US home prices from public sales data.

> 🚧 **Active, ongoing project.** Milestones 1–2 are complete; geospatial features, a price model and an interactive map are being built next. See [Roadmap](#roadmap).

Public property-sales data is messy: every county names its columns differently, prices come as `"$415,000"`, coordinates are sometimes `(0, 0)`, and duplicates are common. This project turns that into a clean, consistent dataset and builds analysis, an API and a map on top of it.

## Roadmap

| Milestone | Status |
|---|---|
| 1. Ingestion & cleaning pipeline, CLI, tests, CI | ✅ done |
| 2. REST API (FastAPI) for summaries and lookups | ✅ done |
| 3. Geospatial features from OpenStreetMap (schools, transit, parks) | ⏳ next |
| 4. Price-estimate model | planned |
| 5. Interactive web map | planned |

## Quick start

```bash
git clone https://github.com/davidchupp/US_Housing_Explorer.git
cd US_Housing_Explorer
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                                  # run tests
housing-explorer clean data/sample/sales_sample.csv -o data/processed/clean.csv
housing-explorer summary data/sample/sales_sample.csv
```

Example output:

```
rows in: 14  rows kept: 9
  dropped      1  coordinates_outside_us
  dropped      1  duplicate
  dropped      1  missing_required_value
  dropped      1  price_out_of_range
  dropped      1  sqft_out_of_range
```

## REST API

```bash
pip install -e ".[api]"
housing-explorer serve data/sample/sales_sample.csv
```

Then open http://127.0.0.1:8000/docs for interactive documentation.

The file is loaded and cleaned once at startup. To run with uvicorn directly:

```bash
HOUSING_DATA=data/sample/sales_sample.csv uvicorn housing_explorer.api:create_app --factory
```

| Endpoint | Description |
|---|---|
| `GET /health` | Service status and number of sales loaded |
| `GET /overview` | Dataset size, date range, price range and the cleaning report |
| `GET /zips?min_sales=3` | Median price and price per sqft by ZIP code |
| `GET /zips/{zip_code}` | One ZIP code: summary, price range and monthly trend |
| `GET /trends/monthly?zip_code=` | Sale count and median price per month |
| `GET /sales` | Search sales: `zip_code`, `min_price`, `max_price`, `min_bedrooms`, `sort`, `limit`, `offset` |
| `GET /sales/nearby?lat=&lon=&radius_km=2` | Sales within a radius of a point, closest first |
| `GET /sales/{sale_id}` | One sale by ID |

Example:

```bash
curl "http://127.0.0.1:8000/sales?zip_code=78704&sort=-sale_price&limit=1"
```

```json
{
  "total": 3,
  "limit": 1,
  "offset": 0,
  "items": [
    {
      "sale_id": "1008",
      "sale_price": 520000,
      "sale_date": "2025-04-08",
      "sqft": 2400,
      "bedrooms": 4,
      "bathrooms": 3,
      "latitude": 30.25,
      "longitude": -97.79,
      "zip_code": "78704",
      "price_per_sqft": 216.67
    }
  ]
}
```

`sort` accepts `sale_date`, `sale_price`, `price_per_sqft` or `sqft`; prefix with `-` for descending. Invalid parameters return `422`, unknown ZIPs or sale IDs return `404`.

## How cleaning works

- **Column mapping:** known aliases (`Sale Price`, `price`, `SALEPRICE` …) map to one schema.
- **Type parsing:** currency strings, thousands separators, dates and ZIP+4 codes are normalised.
- **Validation:** rows are dropped, with a reason, when required values are missing, prices or square footage are implausible, or coordinates fall outside the US.
- **Deduplication:** by sale ID when available, otherwise by price + date + location.
- **Derived fields:** `price_per_sqft`.

Every dropped row is counted in a `CleaningReport`, so nothing disappears silently.

## Project layout

```
src/housing_explorer/
  ingest.py     load + clean raw CSVs
  geo.py        distance helpers (haversine, nearest point)
  stats.py      summaries by ZIP code and month
  queries.py    JSON-ready queries used by the API (filters, paging, nearby search)
  api.py        FastAPI application
  cli.py        command-line interface (clean, summary, serve)
tests/          pytest suite
data/sample/    small hand-made sample used by the tests (not real sales)
```

## Data sources (planned)

- County assessor / open-data portal sales exports
- US Census American Community Survey (income, housing by tract)
- OpenStreetMap (points of interest)

## License

MIT
