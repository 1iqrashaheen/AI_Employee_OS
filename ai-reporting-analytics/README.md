# AI Reporting and Analytics (Module 9, AI Employee OS)

Sales, revenue, customer and forecast reports with charts and short AI explanations. The data comes from the shared backend (customers and invoice records).

## Setup
```
python -m pip install -r requirements.txt
python app.py
```
Then open http://127.0.0.1:5000 in your browser.

## Where the data comes from
The module picks its data source automatically:

| Source | When it is used |
|---|---|
| Saved backend data (`data/backend_export/`) | Default. A saved copy of the backend API responses (`customers.json`, `records.json`) |
| Live backend API | `REPORTS_SOURCE=api` |
| Sample CSV data | `REPORTS_SOURCE=csv` (run `python generate_data.py` first) |

How backend data is used:
- Sales = records with `type = invoice` (`GET /api/v1/records?type=invoice`). Invoices with status `draft` or `cancelled` are ignored. Status `paid` or `completed` counts as paid, anything else as unpaid.
- Customers = `GET /api/v1/customers`. Invoices are linked to customers by `customer_id`.
- Expenses: the backend has no expense record type yet, so expense and profit reports are hidden for backend data. They are shown with the sample CSV data.

## Using the live backend
Start the backend, then set these variables before running `app.py`:
```
$env:REPORTS_SOURCE="api"
$env:BACKEND_URL="http://localhost:8000"
$env:REPORTS_EMAIL="your_login_email"
$env:REPORTS_PASSWORD="your_password"
python app.py
```

## Optional: AI explanations with Claude
Without an API key, the app uses a rule-based explanation. To use Claude, set the key before running `app.py`:
```
$env:ANTHROPIC_API_KEY="your_key_here"   (PowerShell)
set ANTHROPIC_API_KEY=your_key_here      (CMD)
```
The page shows "Source: claude" or "Source: rule-based" under each explanation.

## Run the tests (checked calculations)
```
python -m pytest -v
```
The tests check totals, monthly profit, top customers, the forecast and the backend invoice mapping against values calculated by hand.

## Files
- `reports.py`: data loading (saved backend data, live API or CSV), calculations and the forecast
- `ai_explain.py`: short AI explanations (Claude API or rule-based)
- `app.py`: Flask server with the `/api/report` endpoint
- `templates/index.html`: report page and charts (Chart.js)
- `test_reports.py`: tests for the calculations
- `generate_data.py`: creates the sample CSV data
- `data/backend_export/`: saved backend API responses
- `screenshots/`: testing evidence

## Reports included
- Summary: revenue, unpaid amount (plus expenses, profit and margin when expense data exists)
- Monthly revenue chart
- Top customers table
- 3-month revenue forecast
- Expenses by category chart (only with expense data)

## Limitations and future work
- The backend has no expense type yet, so expenses and profit are only available with the sample CSV data. Once an expense record type is added, `load_api()` in `reports.py` can read it.
- The saved backend data was created by running the backend locally and adding demo customers and invoices through its API. Invoice dates were spread over 12 months so the forecast has enough history.
- The forecast is a simple linear trend with no seasonality, and only runs when there are at least 6 months of data.
- Reports are not yet filtered by date range.
