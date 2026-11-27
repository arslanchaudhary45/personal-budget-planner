#!/usr/bin/env python3
"""Personal Budget Planner — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`main`, then renders a page or
redirects. All rules (validation, report rows, statuses) live in
``main.py``; nothing about budgets is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 main.py --help
"""

from __future__ import annotations

import os
import sys
from datetime import date

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main as budget

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Personal Budget Planner"
APP_TAGLINE = "Set monthly budgets and compare planned spending with actual expenses"


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}


def current_month() -> str:
    """Return the current month as ``YYYY-MM``."""
    return date.today().strftime("%Y-%m")


@app.route("/")
def index() -> str:
    """Dashboard: month picker, report rows, stats and the expense table."""
    month = request.args.get("month") or current_month()
    try:
        budget.valid_month(month)
        report = budget.monthly_report(month)
    except budget.BudgetError as exc:
        flash(f"Invalid month {month!r}; showing the current month.", "error")
        return redirect(url_for("index"))
    category_filter = (request.args.get("category") or "").strip()
    expenses = budget.list_expenses(month, category_filter or None)
    categories = budget.list_categories()
    stats = {
        "budgeted": report["total_budgeted"],
        "spent": report["total_spent"],
        "remaining": report["total_remaining"],
        "categories": len(report["rows"]),
    }
    return render_template("index.html", month=month, rows=report["rows"],
                           stats=stats, expenses=expenses,
                           categories=categories,
                           category_filter=category_filter,
                           money=budget.money)


@app.route("/set-budget", methods=["POST"])
def set_budget():
    """Set (or update) a budget from the dashboard form, then go back."""
    month = (request.form.get("month") or "").strip() or current_month()
    category = (request.form.get("category") or "").strip()
    try:
        amount = budget.positive_amount(request.form.get("amount", ""))
        entry, updated = budget.set_budget(category, month, amount)
    except budget.BudgetError as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("index", month=month))
    verb = "Updated budget" if updated else "Budget set"
    flash(f"{verb}: {entry['category']} — {month}: "
          f"{budget.money(entry['amount'])}.", "success")
    return redirect(url_for("index", month=month))


@app.route("/add-expense", methods=["POST"])
def add_expense():
    """Add an expense from the dashboard form, then go back."""
    month = (request.form.get("month") or "").strip() or current_month()
    try:
        amount = budget.positive_amount(request.form.get("amount", ""))
        expense_date = budget.valid_date(request.form.get("date", ""))
        expense = budget.add_expense(
            request.form.get("category", ""), amount, expense_date,
            request.form.get("note", ""))
    except budget.BudgetError as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("index", month=month))
    flash(f"Expense #{expense['id']} added: {expense['category']} "
          f"{budget.money(expense['amount'])} on {expense['date']}.",
          "success")
    return redirect(url_for("index", month=expense["date"][:7]))


@app.route("/delete-expense/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id: int):
    """Delete an expense, then go back to the month view."""
    month = request.args.get("month") or current_month()
    try:
        expense = budget.delete_expense(expense_id)
    except budget.BudgetError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index", month=month))
    flash(f"Deleted expense #{expense_id} ({expense['category']} "
          f"{budget.money(expense['amount'])}).", "success")
    return redirect(url_for("index", month=month))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
