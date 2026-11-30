import re
from decimal import Decimal, InvalidOperation


def show_sales_report() -> str:
    """Show invoice totals, paid amounts, and unpaid amounts for the active workspace."""
    return "Sales report requested."


def summarize_invoices(records: list[dict]) -> str:
    """Use Fazeela's invoice status rules and keep totals separate for each currency."""
    totals: dict[str, tuple[Decimal, Decimal, int]] = {}
    for record in records:
        status = record.get("status")
        if record.get("type") != "invoice" or status in ("draft", "cancelled") or record.get("amount") is None:
            continue
        currency = record.get("currency")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("An invoice has an invalid currency.")
        try:
            amount = Decimal(str(record["amount"]))
        except InvalidOperation as error:
            raise ValueError("An invoice has an invalid amount.") from error
        if not amount.is_finite() or not 0 <= amount <= 10**16:
            raise ValueError("An invoice has an invalid amount.")
        if status not in ("pending", "approved", "paid", "completed"):
            raise ValueError("An invoice has an unknown status.")
        paid, unpaid, count = totals.get(currency, (Decimal(0), Decimal(0), 0))
        if status in ("paid", "completed"):
            paid += amount
        else:
            unpaid += amount
        totals[currency] = (paid, unpaid, count + 1)

    if not totals:
        return "No reportable invoices found in your workspace."
    rows = [
        f"{currency} | {count} invoice{'s' if count != 1 else ''} | "
        f"Invoiced {paid + unpaid:,.2f} | Paid {paid:,.2f} | Unpaid {unpaid:,.2f}"
        for currency, (paid, unpaid, count) in sorted(totals.items())
    ]
    return "\n".join(("Workspace sales report (all time)", *rows))
