import os

from flask import Flask, jsonify, render_template, request
from urllib.error import HTTPError

import reports as R
from ai_explain import explain

app = Flask(__name__)


class MixedCurrencyError(ValueError):
    """A single report cannot total amounts in different currencies."""


def _all(token=None):
    sales, expenses, customers = R.load_api(token) if token else R.load()
    m = R.monthly(sales, expenses)
    has_sales = len(sales) > 0
    currencies = sales["currency"].dropna().unique() if "currency" in sales else []
    if len(currencies) > 1:
        raise MixedCurrencyError("The available invoices use multiple currencies. A single-currency report cannot total them.")
    currency = currencies[0] if len(currencies) else "Rs"
    return {
        "source": {"api": "live backend API", "export": "backend data (saved copy of the API responses)", "csv": "sample CSV data"}["api" if token else R.data_source()],
        "currency": "Rs" if currency == "Rs" else currency,
        "has_sales": has_sales,
        "summary": R.summary(sales, expenses),
        "monthly": m.to_dict("records"),
        "expenses": R.expense_by_category(expenses).to_dict("records"),
        "customers": R.top_customers(sales).to_dict("records"),
        "new_customers": R.new_customers_per_month(customers).to_dict("records"),
        "forecast": R.forecast(m),
    }


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/report")
def report():
    authorization = request.headers.get("Authorization")
    if authorization and not authorization.startswith("Bearer "):
        return jsonify({"error": "Use a workspace bearer token."}), 401
    token = authorization.removeprefix("Bearer ").strip() if authorization else None
    if authorization and not token:
        return jsonify({"error": "Use a workspace bearer token."}), 401
    try:
        d = _all(token)
    except HTTPError as e:
        if e.code in (401, 403):
            return jsonify({"error": "Workspace access was denied."}), e.code
        return jsonify({"error": "The workspace backend could not load the report."}), 502
    except MixedCurrencyError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:  # backend down, wrong login, etc.
        return jsonify({"error": f"Could not load data: {e}"}), 502
    d["explanations"] = {}
    if d["has_sales"]:
        kinds = ["summary", "monthly", "customers", "forecast"]
        if d["summary"]["has_expenses"]:
            kinds.append("expenses")
        d["explanations"] = {k: explain(k, d[k], d["currency"]) for k in kinds}
    return jsonify(d)


if __name__ == "__main__":
    app.run(debug=True)
