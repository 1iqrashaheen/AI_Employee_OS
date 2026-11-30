import os

from flask import Flask, jsonify, render_template

import reports as R
from ai_explain import explain

app = Flask(__name__)


def _all():
    sales, expenses, customers = R.load()
    m = R.monthly(sales, expenses)
    has_sales = len(sales) > 0
    currency = sales["currency"].mode().iloc[0] if has_sales and "currency" in sales else "Rs"
    return {
        "source": {"api": "live backend API", "export": "backend data (saved copy of the API responses)", "csv": "sample CSV data"}[R.data_source()],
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
    try:
        d = _all()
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
