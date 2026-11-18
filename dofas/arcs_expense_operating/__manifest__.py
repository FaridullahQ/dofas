{
    "name": "ARCS Donor Mgmt - Operating Expenses",
    "version": "17.0.1.1.1",
    "summary": "A dedicated 'Operating Expenses' form for recurring running costs "
               "(Salaries, Per Diem, Fuel ...) with requester and activity auto-fill.",
    "description": """
ARCS Operating Expenses
=========================
A separate menu and form, over the existing expense record, for the recurring
operating costs listed under Master Data > Expense Types.

What it adds
------------
- Requesting unit: pick "Requested By" and Employee Code, Region, Province,
  Department, Department Manager and Budget Holder fill in from the employee's
  own HR department (the same auto-fill Acquisition Requests already use).
- Activity / Project / Program: pick an Activity and its Project and Program
  fill in, with each level's Planned Cost and Available Amount shown.
- Expense details: Expense Type (required on this form), Description, optional
  Period from/to and Quantity x Unit Rate (the amount is calculated, still
  editable; each type can define its own unit - days, litres, nights ...).
- At Submit, a type, a description and at least one attachment are required.

Deliberately additive
---------------------
- No existing module is modified. Operating expenses ARE ordinary expenses:
  same Submit / Approve / Post steps, budget hard stop, journal entry, reports.
  They are told apart by a flag set only by the new menu.
- The form inherits the standard expense form (primary view), so fields that
  funding-model modules add to it - the Revolving Fund Cycle, the
  Reimbursement Claim - appear here automatically and keep working.
- Every other expense form and flow behaves exactly as before.
""",
    "category": "Accounting/ARCS Donor Management",
    "license": "LGPL-3",
    "author": "ARCS",
    "depends": ["arcs_expense_type", "arcs_zone", "arcs_program"],
    "data": [
        "data/arcs_expense_type_units.xml",
        "views/arcs_expense_type_views.xml",
        "views/arcs_expense_operating_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "auto_install": False,
}
