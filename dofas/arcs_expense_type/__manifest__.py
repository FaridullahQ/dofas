{
    "name": "ARCS Donor Mgmt - Expense Types",
    "version": "17.0.1.0.1",
    "summary": "A configurable list of expense types (Salaries, Per Diem, Fuel Cost ...) "
               "that can be chosen on every expense, with filtering and grouping.",
    "description": """
ARCS Expense Types
====================
Adds a maintainable master list of Expense Types and an optional
"Expense Type" field on arcs.expense.

Deliberately additive and classification-only:
- No existing module is modified. The field is optional, so every flow that
  creates expenses today (the form, Acquisition Requests, Multi-Donor shared
  costs) keeps working unchanged and simply leaves the type blank.
- No accounting, budget, commitment or approval behaviour changes. The
  Expense Account, Budget Line and journal entry logic are untouched.
- The types are ordinary records (Master Data > Expense Types), pre-loaded
  once with the initial eleven and never overwritten on upgrade, so Finance
  can add, rename, reorder or archive types without any code change.
""",
    "category": "Accounting/ARCS Donor Management",
    "license": "LGPL-3",
    "author": "ARCS",
    "depends": ["mail", "arcs_expense"],
    "data": [
        "security/ir.model.access.csv",
        "data/arcs_expense_type_data.xml",
        "views/arcs_expense_type_views.xml",
        "views/arcs_expense_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "auto_install": False,
}
