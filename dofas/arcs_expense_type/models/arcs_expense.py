from odoo import fields, models


class ArcsExpense(models.Model):
    _inherit = "arcs.expense"

    expense_type_id = fields.Many2one(
        "arcs.expense.type", string="Expense Type", index=True, tracking=True,
        ondelete="restrict",
        help="What kind of cost this is (e.g. Per Diem, Fuel Cost). Optional - used for "
             "filtering and grouping only; it does not change accounting or budget checks.")
