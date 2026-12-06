"""Checked calculations: small data set whose answers are known by hand."""
import pandas as pd
import reports as R

sales = pd.DataFrame({"date": pd.to_datetime(["2026-01-05", "2026-01-20", "2026-02-10"]),
                      "customer": ["A", "B", "A"], "amount": [1000, 2000, 3000],
                      "status": ["paid", "unpaid", "paid"]})
expenses = pd.DataFrame({"date": pd.to_datetime(["2026-01-01", "2026-02-01"]),
                         "category": ["Rent", "Rent"], "amount": [500, 700]})
for d in (sales, expenses):
    d["month"] = d["date"].dt.to_period("M").astype(str)


def test_summary():
    s = R.summary(sales, expenses)
    assert s["revenue"] == 6000 and s["expenses"] == 1200
    assert s["profit"] == 4800 and s["unpaid"] == 2000 and s["margin_pct"] == 80.0


def test_monthly():
    m = R.monthly(sales, expenses).set_index("month")
    assert m.loc["2026-01", "revenue"] == 3000 and m.loc["2026-01", "profit"] == 2500
    assert m.loc["2026-02", "revenue"] == 3000 and m.loc["2026-02", "profit"] == 2300


def test_top_customer():
    t = R.top_customers(sales)
    assert t.iloc[0]["customer"] == "A" and t.iloc[0]["total"] == 4000


def test_forecast_needs_enough_data():
    assert R.forecast(R.monthly(sales, expenses))["ok"] is False  # only 2 months of data


def test_forecast_linear():
    df = pd.DataFrame({"month": [f"2026-0{i}" for i in range(1, 7)], "revenue": [100, 200, 300, 400, 500, 600]})
    f = R.forecast(df)
    assert f["ok"] and [r["revenue"] for r in f["forecast"]] == [700, 800, 900]


def test_invoices_to_sales_uses_backend_fields():
    customers = [{"id": "c1", "name": "Ali Traders"}, {"id": "c2", "name": "Noor Textiles"}]
    records = [
        {"type": "invoice", "amount": "1000.00", "status": "paid", "currency": "USD",
         "customer_id": "c1", "created_at": "2026-01-05T10:00:00Z"},
        {"type": "invoice", "amount": "2000.00", "status": "pending", "currency": "USD",
         "customer_id": "c2", "created_at": "2026-01-20T10:00:00Z"},
        {"type": "invoice", "amount": "500.00", "status": "cancelled", "currency": "USD",
         "customer_id": "c1", "created_at": "2026-02-01T10:00:00Z"},   # ignored
        {"type": "quotation", "amount": "900.00", "status": "approved", "currency": "USD",
         "customer_id": "c1", "created_at": "2026-02-02T10:00:00Z"},   # not an invoice
    ]
    df = R.invoices_to_sales(records, customers)
    assert len(df) == 2
    assert df["amount"].sum() == 3000
    assert list(df["status"]) == ["paid", "unpaid"]
    assert list(df["customer"]) == ["Ali Traders", "Noor Textiles"]


def test_saved_backend_export_loads():
    sales, expenses, customers = R.load_export("data/backend_export")
    assert len(sales) > 0 and len(customers) > 0 and len(expenses) == 0
    assert set(sales["status"]) <= {"paid", "unpaid"}
    assert sales["customer"].ne("Unknown").all()


def test_summary_preserves_fractional_amounts():
    fractional_sales = sales.assign(amount=[25.50, 35.75, 10.01])
    fractional_expenses = expenses.assign(amount=[5.05, 12.25])
    summary = R.summary(fractional_sales, fractional_expenses)
    assert summary["revenue"] == 71.26
    assert summary["expenses"] == 17.30
    assert summary["unpaid"] == 35.75
    assert summary["profit"] == 53.96


def test_report_rejects_mixed_currencies(monkeypatch):
    from app import app

    mixed_sales = sales.assign(currency=["USD", "PKR", "USD"])
    monkeypatch.setattr(R, "load", lambda: (mixed_sales, expenses, pd.DataFrame()))
    response = app.test_client().get("/api/report")
    assert response.status_code == 422
    assert "multiple currencies" in response.json["error"]
