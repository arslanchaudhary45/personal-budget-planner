"""Unit tests for the Personal Budget Planner service layer (main.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``main.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``budget.json``.
"""

from __future__ import annotations

import pytest

import main


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(main, "DATA_FILE", tmp_path / "budget.json")


def test_set_budget_creates_and_updates():
    """Setting a budget creates it; setting it again updates it in place."""
    entry, updated = main.set_budget("Food", "2026-11", 20000)
    assert updated is False
    assert entry == {"category": "Food", "month": "2026-11", "amount": 20000.0}
    entry, updated = main.set_budget("food", "2026-11", 25000)
    assert updated is True
    assert entry["amount"] == 25000.0
    assert entry["category"] == "food"
    assert len(main.list_budgets("2026-11")) == 1


def test_set_budget_rejects_bad_input():
    """Blank categories, bad months and non-positive amounts are refused."""
    with pytest.raises(main.BudgetError, match="Category is required"):
        main.set_budget("   ", "2026-11", 100)
    with pytest.raises(main.BudgetError, match="month must be YYYY-MM"):
        main.set_budget("Food", "2026-13", 100)
    with pytest.raises(main.BudgetError, match="month must be YYYY-MM"):
        main.set_budget("Food", "Nov 2026", 100)
    with pytest.raises(main.BudgetError, match="amount must be greater than 0"):
        main.set_budget("Food", "2026-11", 0)
    with pytest.raises(main.BudgetError, match="amount must be greater than 0"):
        main.set_budget("Food", "2026-11", -5)
    with pytest.raises(main.BudgetError, match="amount must be a number"):
        main.set_budget("Food", "2026-11", "abc")


def test_add_expense_happy_path():
    """An expense gets an id, is stored, and ids keep increasing."""
    first = main.add_expense("Food", 1500, "2026-11-05", "Groceries")
    assert first["id"] == 1
    assert first["category"] == "Food"
    assert first["amount"] == 1500.0
    assert first["date"] == "2026-11-05"
    assert first["note"] == "Groceries"
    second = main.add_expense("Food", 200, "2026-11-06")
    assert second["id"] == 2
    assert second["note"] == ""


def test_add_expense_rejects_bad_input():
    """Bad categories, amounts and dates are refused."""
    with pytest.raises(main.BudgetError, match="Category is required"):
        main.add_expense("", 100, "2026-11-05")
    with pytest.raises(main.BudgetError, match="amount must be greater than 0"):
        main.add_expense("Food", 0, "2026-11-05")
    with pytest.raises(main.BudgetError, match="amount must be a number"):
        main.add_expense("Food", "lots", "2026-11-05")
    with pytest.raises(main.BudgetError, match="date must be YYYY-MM-DD"):
        main.add_expense("Food", 100, "05/11/2026")
    with pytest.raises(main.BudgetError, match="not a real calendar date"):
        main.add_expense("Food", 100, "2026-02-30")
    with pytest.raises(main.BudgetError, match="not a real calendar date"):
        main.add_expense("Food", 100, "2026-11-31")


def test_list_budgets_sorted_and_empty():
    """Budgets for a month are sorted by category; other months excluded."""
    main.set_budget("Transport", "2026-11", 5000)
    main.set_budget("Food", "2026-11", 20000)
    main.set_budget("Food", "2026-12", 1000)
    assert [b["category"] for b in main.list_budgets("2026-11")] == [
        "Food", "Transport"]
    assert main.list_budgets("2026-10") == []


def test_list_budgets_rejects_bad_month():
    """Listing budgets for a bad month raises."""
    with pytest.raises(main.BudgetError, match="month must be YYYY-MM"):
        main.list_budgets("2026-13")


def test_list_expenses_filters_and_sorts():
    """Expenses filter by month/category and sort by date then id."""
    main.add_expense("Food", 100, "2026-11-06")
    main.add_expense("Food", 50, "2026-11-05")
    main.add_expense("Transport", 80, "2026-11-05")
    main.add_expense("Food", 70, "2026-12-01")
    assert [e["id"] for e in main.list_expenses("2026-11")] == [2, 3, 1]
    assert [e["id"] for e in main.list_expenses("2026-11", "food")] == [2, 1]
    assert [e["id"] for e in main.list_expenses(category="Transport")] == [3]
    assert len(main.list_expenses()) == 4


def test_list_expenses_rejects_bad_month():
    """Filtering expenses by a bad month raises."""
    with pytest.raises(main.BudgetError, match="month must be YYYY-MM"):
        main.list_expenses("11-2026")


def test_monthly_report_rows_and_totals():
    """The report shows budgeted/spent/remaining/status per category."""
    main.set_budget("Food", "2026-11", 20000)
    main.set_budget("Transport", "2026-11", 5000)
    main.add_expense("Food", 1500, "2026-11-05")
    main.add_expense("Transport", 6000, "2026-11-06")
    main.add_expense("Other", 300, "2026-11-07")
    report = main.monthly_report("2026-11")
    rows = {r["category"]: r for r in report["rows"]}
    assert rows["Food"]["budgeted"] == 20000.0
    assert rows["Food"]["spent"] == 1500.0
    assert rows["Food"]["remaining"] == 18500.0
    assert rows["Food"]["status"] == "UNDER by 18,500.00"
    assert rows["Food"]["badge"] == "green"
    assert rows["Transport"]["remaining"] == -1000.0
    assert rows["Transport"]["status"] == "OVER by 1,000.00"
    assert rows["Transport"]["badge"] == "red"
    assert rows["Transport"]["over"] is True
    assert rows["Other"]["budgeted"] == 0.0
    assert rows["Other"]["status"] == "no budget set"
    assert rows["Other"]["badge"] == "gray"
    assert report["total_budgeted"] == 25000.0
    assert report["total_spent"] == 7800.0
    assert report["total_remaining"] == 17200.0
    assert report["overall_status"] == "UNDER by 17,200.00"


def test_monthly_report_exactly_on_budget_and_empty():
    """Exactly-on-budget is flagged; an empty month reports nothing."""
    main.set_budget("Food", "2026-11", 1000)
    main.add_expense("Food", 1000, "2026-11-05")
    report = main.monthly_report("2026-11")
    assert report["rows"][0]["status"] == "exactly on budget"
    assert report["rows"][0]["remaining"] == 0.0
    empty = main.monthly_report("2026-10")
    assert empty["rows"] == []
    assert empty["total_budgeted"] == 0.0
    assert empty["total_spent"] == 0.0


def test_monthly_report_rejects_bad_month():
    """A report for a bad month raises."""
    with pytest.raises(main.BudgetError, match="month must be YYYY-MM"):
        main.monthly_report("2026-13")


def test_delete_expense_removes_and_missing_raises():
    """Deleting removes the expense; a missing id is an error."""
    main.add_expense("Food", 100, "2026-11-05")
    deleted = main.delete_expense(1)
    assert deleted["category"] == "Food"
    assert main.list_expenses() == []
    with pytest.raises(main.BudgetError, match="No expense with id 1"):
        main.delete_expense(1)


def test_list_categories():
    """Categories come from budgets and expenses, sorted case-insensitively."""
    main.set_budget("Transport", "2026-11", 5000)
    main.add_expense("Food", 100, "2026-11-05")
    assert main.list_categories() == ["Food", "Transport"]


def test_load_data_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted budget.json starts empty instead of crashing."""
    bad_file = tmp_path / "budget.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(main, "DATA_FILE", bad_file)
    assert main.load_data() == {"budgets": [], "expenses": []}
    assert main.list_budgets("2026-11") == []


def test_load_data_survives_non_object_file(tmp_path, monkeypatch):
    """A JSON file that is not an object starts empty."""
    bad_file = tmp_path / "budget.json"
    bad_file.write_text("[1, 2, 3]", encoding="utf-8")
    monkeypatch.setattr(main, "DATA_FILE", bad_file)
    assert main.load_data() == {"budgets": [], "expenses": []}


def test_validators_accept_good_values():
    """The argparse-style validators pass good values through."""
    assert main.valid_month("2026-11") == "2026-11"
    assert main.valid_date("2026-02-28") == "2026-02-28"
    assert main.positive_amount("1500") == 1500.0
    assert main.positive_amount(12.5) == 12.5


def test_empty_store():
    """A fresh store has no budgets, expenses or report rows."""
    assert main.load_data() == {"budgets": [], "expenses": []}
    assert main.list_expenses() == []
    assert main.monthly_report("2026-11")["rows"] == []
