"""Short explanations. Uses Claude if ANTHROPIC_API_KEY is set, otherwise rule-based."""
import json
import os
import urllib.request


_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _m(month):
    """'2026-06' -> 'Jun 2026'"""
    return f"{_MON[int(month[5:7]) - 1]} {month[:4]}"


def _rule_based(kind, data):
    if kind == "summary" and not data.get("has_expenses", True):
        return (f"Total invoiced revenue was Rs {data['revenue']:,} across {data['invoices']} invoices. "
                f"Rs {data['unpaid']:,} is still unpaid, so collecting it should be a priority.")
    if kind == "monthly" and not any(r["expenses"] for r in data):
        best = max(data, key=lambda r: r["revenue"])
        worst = min(data, key=lambda r: r["revenue"])
        return (f"The highest revenue was in {_m(best['month'])} (Rs {int(best['revenue']):,}) and the lowest "
                f"in {_m(worst['month'])} (Rs {int(worst['revenue']):,}).")
    if kind == "summary":
        s = data
        word = "profit" if s["profit"] >= 0 else "loss"
        return (f"Total revenue was Rs {s['revenue']:,} and expenses were Rs {s['expenses']:,}, "
                f"giving a {word} of Rs {abs(s['profit']):,} ({s['margin_pct']}% margin). "
                f"Rs {s['unpaid']:,} is still unpaid, so collecting it should be a priority.")
    if kind == "monthly":
        best = max(data, key=lambda r: r["profit"])
        worst = min(data, key=lambda r: r["profit"])
        first, last = data[0]["revenue"], data[-1]["revenue"]
        ch = (last - first) / first * 100 if first else 0
        return (f"The highest profit was in {_m(best['month'])} (Rs {int(best['profit']):,}) and the lowest "
                f"in {_m(worst['month'])} (Rs {int(worst['profit']):,}). From the first month to the last, "
                f"revenue changed by {ch:+.1f}%.")
    if kind == "expenses":
        total = sum(r["total"] for r in data)
        top = data[0]
        return (f"The largest expense is {top['category']} at Rs {int(top['total']):,} "
                f"({top['total'] / total * 100:.0f}% of total expenses).")
    if kind == "customers":
        top = data[0]
        total = sum(r["total"] for r in data)
        return (f"The top customer is {top['customer']} (Rs {int(top['total']):,}). "
                f"The top {len(data)} customers together bought Rs {int(total):,}.")
    if kind == "forecast":
        if not data.get("ok"):
            return data["message"]
        f = data["forecast"]
        d = "growing" if data["monthly_change"] >= 0 else "falling"
        return (f"Revenue has been {d} by about Rs {abs(data['monthly_change']):,} per month. "
                f"The estimate for {_m(f[0]['month'])} is Rs {f[0]['revenue']:,}. "
                f"This is only an estimate, not a guarantee.")
    return ""


def _cur(text, currency):
    return text.replace("Rs ", f"{currency} ") if currency != "Rs" else text


def explain(kind, data, currency="Rs"):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return {"text": _cur(_rule_based(kind, data), currency), "source": "rule-based"}
    try:
        prompt = ("You are a business analyst. In 2-3 simple sentences, explain these "
                  f"{kind} numbers for a small business owner (currency: {currency}). Use plain language, no markdown.\n"
                  + json.dumps(data, default=str))
        body = json.dumps({"model": "claude-sonnet-4-6", "max_tokens": 300,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            out = json.load(r)
        return {"text": out["content"][0]["text"], "source": "claude"}
    except Exception:
        return {"text": _cur(_rule_based(kind, data), currency), "source": "rule-based (API failed)"}
