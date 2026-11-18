from odoo import api, fields, models


class ArcsExpenseType(models.Model):
    """A kind of cost (Salaries, Per Diem, Fuel Cost ...). A pure classification
    used to tag, filter and group expenses - it carries no accounting or budget
    behaviour of its own. The list is organisation-wide (not per company), like
    donors, so one set of types serves every company."""

    _name = "arcs.expense.type"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Expense Type"
    _order = "sequence, name"

    name = fields.Char(string="Expense Type", required=True, translate=True, tracking=True)
    code = fields.Char(
        required=True, index=True, tracking=True,
        help="Short unique code, e.g. PD for Per Diem. Always stored in capitals.")
    sequence = fields.Integer(default=10, help="Controls the order types are listed in.")
    description = fields.Text(help="What costs belong under this type.")
    active = fields.Boolean(
        default=True, tracking=True,
        help="Archive a type to stop it being offered on new expenses. Expenses that "
             "already use it keep it.")

    _sql_constraints = [
        ("code_uniq", "unique(code)", "The expense type code must be unique."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("code"):
            vals["code"] = vals["code"].strip().upper()
        return super().write(vals)
