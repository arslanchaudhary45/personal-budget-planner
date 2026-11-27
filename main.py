#!/usr/bin/env python3
"""Personal Budget Planner — set monthly budgets and compare planned
spending with actual expenses. Data is stored in ``budget.json`` next
to this file.

Architecture
------------
This module is the **service layer**: pure typed functions that own
the data and the rules (``load_data`` / ``save_data`` plus
``set_budget``, ``add_expense``, ``list_budgets``,
``list_expenses``, ``monthly_report`` and ``delete_expense``).
They raise :class:`BudgetError` on bad input instead of printing or
exiting, so the command-line app and the Flask web app (``app.py``)
can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print
the results. ``app.py`` does the same for HTTP requests.

Usage examples:
    python3 main.py set-budget --category Food --month 2026-11 --amount 20000
    python3 main.py add-expense --category Food --amount 1500 --date 2026-11-05 --note "Groceries"
    python3 main.py list-budgets --month 2026-11
    python3 main.py list-expenses --month 2026-11
    python3 main.py report --month 2026-11
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "budget.json"
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


class BudgetError(ValueError):
    """Raised when a budget operation is invalid (bad input, missing item)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_data() -> dict:
    """Load stored data, or return an empty store if none exists yet.

    A corrupted or malformed data file starts empty (with a warning
    on stderr) instead of crashing.
    """
    if not DATA_FILE.exists():
        return {"budgets": [], "expenses": []}
    try:
        with DATA_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"Warning: could not read {DATA_FILE}: {exc}; starting "
              "with an empty store.", file=sys.stderr)
        return {"budgets": [], "expenses": []}
    if not isinstance(data, dict):
        print(f"Warning: {DATA_FILE} is not a JSON object; starting "
              "with an empty store.", file=sys.stderr)
        return {"budgets": [], "expenses": []}
    data.setdefault("budgets", [])
    data.setdefault("expenses", [])
    return data


def save_data(data: dict) -> None:
    """Persist data atomically-ish (write then replace)."""
    tmp = DATA_FILE.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    tmp.replace(DATA_FILE)


# ---------------------------------------------------------------------------
# Validation helpers (raise BudgetError; also usable as argparse types,
# since argparse treats a ValueError from a type callable as invalid)
# ---------------------------------------------------------------------------

def parse_month(value: str) -> str:
    """Validate a ``YYYY-MM`` month string and return it unchanged.

    Raises :class:`BudgetError` on bad input.
    """
    if not isinstance(value, str) or not MONTH_RE.match(value):
        raise BudgetError(
            f"month must be YYYY-MM, e.g. 2026-11 (got {value!r})")
    return value


def valid_month(value: str) -> str:
    """Validate a ``YYYY-MM`` month (argparse type / service validator)."""
    return parse_month(value)


def parse_date_value(value: str) -> str:
    """Validate a ``YYYY-MM-DD`` real calendar date and return it.

    Raises :class:`BudgetError` on a bad format or a non-existent date.
    """
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise BudgetError(
            f"date must be YYYY-MM-DD, e.g. 2026-11-05 (got {value!r})")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise BudgetError(f"not a real calendar date: {value!r}")
    return value


def valid_date(value: str) -> str:
    """Validate a ``YYYY-MM-DD`` date (argparse type / service validator)."""
    return parse_date_value(value)


def parse_amount(value: float | str) -> float:
    """Validate an amount (number, greater than 0) and return it as float.

    Raises :class:`BudgetError` on a non-number or a non-positive amount.
    """
    if isinstance(value, str):
        try:
            amount = float(value)
        except ValueError:
            raise BudgetError(f"amount must be a number (got {value!r})")
    elif isinstance(value, (int, float)):
        amount = float(value)
    else:
        raise BudgetError(f"amount must be a number (got {value!r})")
    if amount <= 0:
        raise BudgetError("amount must be greater than 0")
    return amount


def positive_amount(value: float | str) -> float:
    """Validate a positive amount (argparse type / service validator)."""
    return parse_amount(value)


def _validate_category(category: str) -> str:
    """Strip and validate a category name; raises BudgetError if blank."""
    category = (category or "").strip()
    if not category:
        raise BudgetError("Category is required.")
    return category


def money(amount: float) -> str:
    """Format an amount with two decimals, no currency symbol."""
    return f"{amount:,.2f}"


# ---------------------------------------------------------------------------
# Service operations (load, validate, mutate, save, return the result)
# ---------------------------------------------------------------------------

def set_budget(category: str, month: str, amount: float | str) -> tuple[dict, bool]:
    """Set (or update) a monthly budget and return ``(budget, updated)``.

    ``updated`` is True when an existing budget for the same category
    and month was replaced. Raises :class:`BudgetError` on a blank
    category, a bad month or a non-positive amount.
    """
    category = _validate_category(category)
    month = parse_month(month)
    amount = parse_amount(amount)
    data = load_data()
    for budget in data["budgets"]:
        if (budget["category"].lower() == category.lower()
                and budget["month"] == month):
            budget["amount"] = amount
            budget["category"] = category  # keep latest capitalisation
            save_data(data)
            return budget, True
    budget = {"category": category, "month": month, "amount": amount}
    data["budgets"].append(budget)
    save_data(data)
    return budget, False


def add_expense(category: str, amount: float | str, date_value: str,
                note: str = "") -> dict:
    """Record an expense, persist it and return it.

    Raises :class:`BudgetError` on a blank category, a non-positive
    amount or a bad date.
    """
    category = _validate_category(category)
    amount = parse_amount(amount)
    date_value = parse_date_value(date_value)
    data = load_data()
    expense_id = max((e["id"] for e in data["expenses"]), default=0) + 1
    expense = {
        "id": expense_id,
        "category": category,
        "amount": amount,
        "date": date_value,
        "note": (note or "").strip(),
    }
    data["expenses"].append(expense)
    save_data(data)
    return expense


def list_budgets(month: str) -> list[dict]:
    """Return the budgets for ``month``, sorted by category name.

    Raises :class:`BudgetError` on a bad month.
    """
    month = parse_month(month)
    budgets = [b for b in load_data()["budgets"] if b["month"] == month]
    budgets.sort(key=lambda b: b["category"].lower())
    return budgets


def list_expenses(month: str | None = None,
                  category: str | None = None) -> list[dict]:
    """Return expenses, optionally filtered by month and/or category.

    Results are sorted by date, then id. Raises :class:`BudgetError`
    on a bad month.
    """
    if month is not None:
        parse_month(month)
    if category is not None:
        category = category.strip()
    expenses = load_data()["expenses"]
    if month:
        expenses = [e for e in expenses if e["date"].startswith(month)]
    if category:
        expenses = [e for e in expenses
                    if e["category"].lower() == category.lower()]
    expenses.sort(key=lambda e: (e["date"], e["id"]))
    return expenses


def list_categories() -> list[str]:
    """Return every category used by any budget or expense, sorted."""
    data = load_data()
    return sorted({b["category"] for b in data["budgets"]}
                  | {e["category"] for e in data["expenses"]},
                  key=str.lower)


def monthly_report(month: str) -> dict:
    """Return the monthly report for ``month``.

    The dict has ``month``, ``rows`` (one per category with
    ``budgeted`` / ``spent`` / ``remaining`` / ``status`` / ``badge`` /
    ``pct`` / ``over``) and the totals ``total_budgeted`` /
    ``total_spent`` / ``total_remaining`` / ``overall_status``.
    Raises :class:`BudgetError` on a bad month.
    """
    month = parse_month(month)
    data = load_data()
    budgeted: dict[str, float] = {}
    for b in data["budgets"]:
        if b["month"] == month:
            budgeted[b["category"]] = budgeted.get(b["category"], 0.0) + b["amount"]
    spent: dict[str, float] = {}
    for e in data["expenses"]:
        if e["date"].startswith(month):
            spent[e["category"]] = spent.get(e["category"], 0.0) + e["amount"]

    rows: list[dict] = []
    total_budgeted = total_spent = 0.0
    for category in sorted(set(budgeted) | set(spent), key=str.lower):
        budget_amount = budgeted.get(category, 0.0)
        spent_amount = spent.get(category, 0.0)
        remaining = budget_amount - spent_amount
        total_budgeted += budget_amount
        total_spent += spent_amount
        if budget_amount == 0:
            status, badge = "no budget set", "gray"
            pct = 100.0 if spent_amount > 0 else 0.0
        elif remaining < 0:
            status, badge = f"OVER by {money(-remaining)}", "red"
            pct = 100.0
        elif remaining == 0:
            status, badge = "exactly on budget", "green"
            pct = 100.0
        else:
            status, badge = f"UNDER by {money(remaining)}", "green"
            pct = (spent_amount / budget_amount) * 100.0
        rows.append({
            "category": category,
            "budgeted": budget_amount,
            "spent": spent_amount,
            "remaining": remaining,
            "status": status,
            "badge": badge,
            "pct": min(pct, 100.0),
            "over": budget_amount > 0 and remaining < 0,
        })
    total_remaining = total_budgeted - total_spent
    overall = ("OVER by " + money(-total_remaining) if total_remaining < 0
               else "UNDER by " + money(total_remaining))
    return {"month": month, "rows": rows,
            "total_budgeted": total_budgeted, "total_spent": total_spent,
            "total_remaining": total_remaining, "overall_status": overall}


def delete_expense(expense_id: int) -> dict:
    """Delete an expense and return it.

    Raises :class:`BudgetError` when no expense has that id.
    """
    data = load_data()
    expense = next((e for e in data["expenses"] if e["id"] == expense_id),
                   None)
    if expense is None:
        raise BudgetError(f"No expense with id {expense_id}.")
    data["expenses"] = [e for e in data["expenses"]
                        if e["id"] != expense_id]
    save_data(data)
    return expense


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def cmd_set_budget(args: argparse.Namespace) -> int:
    """Set a budget from parsed CLI arguments."""
    try:
        budget, updated = set_budget(args.category, args.month, args.amount)
    except BudgetError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    verb = "Updated budget" if updated else "Budget set"
    print(f"{verb}: {budget['category']} — {budget['month']}: "
          f"{money(budget['amount'])}")
    return 0


def cmd_add_expense(args: argparse.Namespace) -> int:
    """Record an expense from parsed CLI arguments."""
    try:
        expense = add_expense(args.category, args.amount, args.date, args.note)
    except BudgetError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    note = f" — {expense['note']}" if expense["note"] else ""
    print(f"Expense #{expense['id']} added: {expense['category']} "
          f"{money(expense['amount'])} on {expense['date']}{note}")
    return 0


def cmd_list_budgets(args: argparse.Namespace) -> int:
    """List budgets for a month from parsed CLI arguments."""
    try:
        budgets = list_budgets(args.month)
    except BudgetError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not budgets:
        print(f"No budgets set for {args.month}.")
        return 0
    print(f"Budgets for {args.month}:")
    for b in budgets:
        print(f"  {b['category']:<20} {money(b['amount']):>12}")
    print(f"  {'TOTAL':<20} {money(sum(b['amount'] for b in budgets)):>12}")
    return 0


def cmd_list_expenses(args: argparse.Namespace) -> int:
    """List expenses from parsed CLI arguments."""
    try:
        expenses = list_expenses(args.month, args.category)
    except BudgetError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not expenses:
        filters = []
        if args.month:
            filters.append(f"month {args.month}")
        if args.category:
            filters.append(f"category {args.category}")
        suffix = f" ({', '.join(filters)})" if filters else ""
        print(f"No expenses recorded{suffix}.")
        return 0
    total = sum(e["amount"] for e in expenses)
    print("Expenses:")
    for e in expenses:
        note = f" — {e['note']}" if e["note"] else ""
        print(f"  #{e['id']:<4} {e['date']}  {e['category']:<15} "
              f"{money(e['amount']):>12}{note}")
    print(f"  Total: {money(total)}  ({len(expenses)} expense(s))")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Print the monthly report from parsed CLI arguments."""
    try:
        report = monthly_report(args.month)
    except BudgetError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    month = args.month
    rows = report["rows"]
    if not rows:
        print(f"Nothing to report for {month}: no budgets or expenses.")
        return 0
    print(f"Budget report for {month}")
    print(f"  {'Category':<15} {'Budgeted':>12} {'Spent':>12} "
          f"{'Remaining':>12}  Status")
    print("  " + "-" * 66)
    for row in rows:
        print(f"  {row['category']:<15} {money(row['budgeted']):>12} "
              f"{money(row['spent']):>12} {money(row['remaining']):>12}  "
              f"{row['status']}")
    print("  " + "-" * 66)
    print(f"  {'TOTAL':<15} {money(report['total_budgeted']):>12} "
          f"{money(report['total_spent']):>12} "
          f"{money(report['total_remaining']):>12}  {report['overall_status']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="budget",
        description="Personal Budget Planner: set monthly budgets and "
                    "compare planned spending with actual expenses.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("set-budget", help="Set (or update) a monthly budget for a category.")
    p.add_argument("--category", required=True, help="Budget category, e.g. Food")
    p.add_argument("--month", required=True, type=valid_month,
                   help="Month as YYYY-MM, e.g. 2026-11")
    p.add_argument("--amount", required=True, type=positive_amount,
                   help="Budget amount, e.g. 20000")
    p.set_defaults(func=cmd_set_budget)

    p = sub.add_parser("add-expense", help="Record an actual expense.")
    p.add_argument("--category", required=True, help="Expense category, e.g. Food")
    p.add_argument("--amount", required=True, type=positive_amount,
                   help="Amount spent, e.g. 1500")
    p.add_argument("--date", required=True, type=valid_date,
                   help="Date as YYYY-MM-DD, e.g. 2026-11-05")
    p.add_argument("--note", default="", help="Optional note, e.g. Groceries")
    p.set_defaults(func=cmd_add_expense)

    p = sub.add_parser("list-budgets", help="List budgets for a month.")
    p.add_argument("--month", required=True, type=valid_month,
                   help="Month as YYYY-MM, e.g. 2026-11")
    p.set_defaults(func=cmd_list_budgets)

    p = sub.add_parser("list-expenses", help="List expenses, optionally filtered.")
    p.add_argument("--month", type=valid_month, default=None,
                   help="Only expenses in this month (YYYY-MM)")
    p.add_argument("--category", default=None, help="Only this category")
    p.set_defaults(func=cmd_list_expenses)

    p = sub.add_parser("report", help="Monthly report: budgeted vs spent vs remaining.")
    p.add_argument("--month", required=True, type=valid_month,
                   help="Month as YYYY-MM, e.g. 2026-11")
    p.set_defaults(func=cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
