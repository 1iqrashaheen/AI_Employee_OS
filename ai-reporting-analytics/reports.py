"""All calculations live here (separate from Flask so they can be tested)."""
import numpy as np
import pandas as pd

MIN_MONTHS_FOR_FORECAST = 6


def load_csv(folder="data"):
    sales = pd.read_csv(f"{folder}/sales.csv", parse_dates=["date"])
    expenses = pd.read_csv(f"{folder}/expenses.csv", parse_dates=["date"])
    customers = pd.read_csv(f"{folder}/customers.csv", parse_dates=["created_at"])
    return _add_month(sales, expenses, customers)


def _add_month(sales, expenses, customers):
    for df in (sales, expenses):
        df["month"] = df["date"].dt.to_period("M").astype(str)
    customers["month"] = customers["created_at"].dt.to_period("M").astype(str)
    return sales, expenses, customers


# ----- Backend API (Hadeed's FastAPI backend) -----
# Sales      = records with type "invoice"   (GET /api/v1/records?type=invoice)
# Customers  = customers                     (GET /api/v1/customers)
# Expenses   = the backend has no expense record type yet, so expenses are empty.
PAID_STATUSES = {"paid", "completed"}
IGNORED_STATUSES = {"draft", "cancelled"}  # not counted as revenue


def invoices_to_sales(records, customers_list):
    """Turn backend invoice records into the sales table used by the reports."""
    names = {c["id"]: c["name"] for c in customers_list}
    rows = []
    for r in records:
        if r.get("type") != "invoice" or r.get("amount") is None:
            continue
        if r.get("status") in IGNORED_STATUSES:
            continue
        rows.append({
            "date": r["created_at"],
            "customer": names.get(r.get("customer_id"), "Unknown"),
            "amount": float(r["amount"]),
            "status": "paid" if r.get("status") in PAID_STATUSES else "unpaid",
            "currency": r.get("currency", "USD"),
        })
    cols = ["date", "customer", "amount", "status", "currency"]
    df = pd.DataFrame(rows, columns=cols)
    df["date"] = pd.to_datetime(df["date"], utc=True).dt.tz_localize(None)
    return df


def customers_to_frame(customers_list):
    cols = ["id", "name", "stage", "created_at"]
    df = pd.DataFrame([{k: c.get(k) for k in cols} for c in customers_list], columns=cols)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True).dt.tz_localize(None)
    return df


def _api_get_all(base, path, token, params=""):
    """Reads every page of a paginated backend list."""
    import json
    import urllib.request
    items, page = [], 1
    while True:
        url = f"{base}/api/v1{path}?page={page}&limit=100{params}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.load(r)
        items += body.get("data") or []
        meta = body.get("meta") or {}
        if page >= meta.get("total_pages", 1):
            return items
        page += 1


def api_login(base, email, password):
    import json
    import urllib.request
    req = urllib.request.Request(
        f"{base}/api/v1/auth/login",
        data=json.dumps({"email": email, "password": password}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["data"]["access_token"]


def load_api(token=None):
    import os
    base = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
    if token is None:
        token = api_login(base, os.environ["REPORTS_EMAIL"], os.environ["REPORTS_PASSWORD"])
    customers_list = _api_get_all(base, "/customers", token)
    records = _api_get_all(base, "/records", token, "&type=invoice")
    sales = invoices_to_sales(records, customers_list)
    expenses = pd.DataFrame({"date": pd.to_datetime([]), "category": [], "amount": []})
    customers = customers_to_frame(customers_list)
    return _add_month(sales, expenses, customers)


EXPORT_DIR = "data/backend_export"


def load_export(folder=EXPORT_DIR):
    """Reads a saved copy of the backend's own API responses (customers.json, records.json)."""
    import json
    with open(f"{folder}/customers.json") as f:
        customers_list = json.load(f)
    with open(f"{folder}/records.json") as f:
        records = json.load(f)
    sales = invoices_to_sales(records, customers_list)
    expenses = pd.DataFrame({"date": pd.to_datetime([]), "category": [], "amount": []})
    return _add_month(sales, expenses, customers_to_frame(customers_list))


def data_source():
    """api = live backend, csv = sample CSV, otherwise the saved backend export if it exists."""
    import os
    choice = os.environ.get("REPORTS_SOURCE")
    if choice in ("api", "csv"):
        return choice
    return "export" if os.path.exists(f"{EXPORT_DIR}/records.json") else "csv"


def load():
    src = data_source()
    return {"api": load_api, "export": load_export}.get(src, load_csv)()


def monthly(sales, expenses):
    rev = sales.groupby("month")["amount"].sum().rename("revenue")
    exp = expenses.groupby("month")["amount"].sum().rename("expenses")
    df = pd.concat([rev, exp], axis=1).fillna(0).sort_index()
    df["profit"] = df["revenue"] - df["expenses"]
    return df.reset_index()


def summary(sales, expenses):
    revenue = round(float(sales["amount"].sum()), 2)
    total_exp = round(float(expenses["amount"].sum()), 2)
    unpaid = round(float(sales.loc[sales["status"] == "unpaid", "amount"].sum()), 2)
    return {"revenue": revenue, "expenses": total_exp, "profit": round(revenue - total_exp, 2),
            "unpaid": unpaid, "invoices": int(len(sales)),
            "has_expenses": bool(len(expenses)),
            "margin_pct": round((revenue - total_exp) / revenue * 100, 1) if revenue else 0}


def expense_by_category(expenses):
    g = expenses.groupby("category")["amount"].sum().sort_values(ascending=False)
    return g.reset_index().rename(columns={"amount": "total"})


def top_customers(sales, n=5):
    g = sales.groupby("customer")["amount"].agg(total="sum", invoices="count")
    return g.sort_values("total", ascending=False).head(n).reset_index()


def new_customers_per_month(customers):
    return customers.groupby("month").size().rename("new_customers").reset_index()


def forecast(monthly_df, steps=3):
    """Simple linear trend. Only runs when there are 6+ months of data."""
    n = len(monthly_df)
    if n < MIN_MONTHS_FOR_FORECAST:
        return {"ok": False,
                "message": f"A forecast needs at least {MIN_MONTHS_FOR_FORECAST} months of data, but only {n} are available."}
    y = monthly_df["revenue"].values
    x = np.arange(n)
    slope, intercept = np.polyfit(x, y, 1)
    last = pd.Period(monthly_df["month"].iloc[-1], freq="M")
    future = [{"month": str(last + i), "revenue": max(0, round(float(slope * (n - 1 + i) + intercept)))}
              for i in range(1, steps + 1)]
    return {"ok": True, "method": "Linear trend (least squares)",
            "monthly_change": round(float(slope)), "forecast": future}
