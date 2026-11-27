# Personal Budget Planner

Set monthly budgets and compare planned spending with actual expenses.

## Setup

```bash
cd personal-budget-planner
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Web app

```bash
cd personal-budget-planner
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app has the same
features as the command line: pick a month, see total budgeted / spent /
remaining, set budgets, add expenses, and view the monthly report with a
progress bar and OVER/UNDER status per category. Set the `PORT`
environment variable to run on a different port.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `main.py`: setting and
updating budgets, adding expenses, listing budgets and expenses, the
monthly report (including over/under and exactly-on-budget), deleting
expenses, validation errors and corrupted data files.

## Architecture

- `main.py` — the service layer: budget rules, validation and storage
  (typed functions, `BudgetError` on bad input). The `cmd_*` functions
  at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input
  and call the service. No budget rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design
  system (same layout, colors and components as the other projects).
- `budget.json` — the data file (created on first use).

## What it does

- Set (or update) a monthly budget per category (`set-budget`)
- Record actual expenses with a date and optional note (`add-expense`)
- List budgets for a month (`list-budgets`)
- List expenses, optionally filtered by month and/or category (`list-expenses`)
- Monthly report per category: budgeted vs spent vs remaining, over/under,
  plus totals (`report`)

Data is stored in `budget.json` in this folder (created automatically on
first use). Python 3.12, standard library only — no third-party packages.

## How to run

```bash
cd personal-budget-planner
python3 main.py --help
```

## Example commands

```bash
# Set budgets for November 2026
python3 main.py set-budget --category Food --month 2026-11 --amount 20000
python3 main.py set-budget --category Transport --month 2026-11 --amount 5000

# Record expenses
python3 main.py add-expense --category Food --amount 1500 --date 2026-11-05 --note "Groceries"
python3 main.py add-expense --category Transport --amount 800 --date 2026-11-06 --note "Bus fare"

# See budgets and expenses
python3 main.py list-budgets --month 2026-11
python3 main.py list-expenses --month 2026-11
python3 main.py list-expenses --category Food

# Monthly report: budgeted vs spent vs remaining, over/under, plus totals
python3 main.py report --month 2026-11
```

Setting a budget for the same category and month again updates it instead
of creating a duplicate. Categories with expenses but no budget appear in
the report with a budget of 0 and are flagged as having no budget set.
