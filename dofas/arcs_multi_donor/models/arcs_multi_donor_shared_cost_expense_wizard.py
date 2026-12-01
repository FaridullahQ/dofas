from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class ArcsMultiDonorSharedCostExpenseWizard(models.TransientModel):
    """Create one draft expense that spends part of a split line's share."""

    _name = "arcs.multi.donor.shared.cost.expense.wizard"
    _description = "Create Expense from Shared Cost Share"

    line_id = fields.Many2one("arcs.multi.donor.shared.cost.line", required=True, readonly=True)
    grant_id = fields.Many2one(related="line_id.grant_id")
    currency_id = fields.Many2one(related="line_id.currency_id")
    remaining_amount = fields.Monetary(related="line_id.remaining_amount", currency_field="currency_id")
    amount = fields.Monetary(required=True, currency_field="currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today)
    partner_id = fields.Many2one("res.partner", string="Supplier")
    description = fields.Char()

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line = self.env["arcs.multi.donor.shared.cost.line"].browse(res.get("line_id"))
        if line:
            res.setdefault("amount", line.remaining_amount)
            res.setdefault("description", line.shared_cost_id.description)
        return res

    def action_create(self):
        self.ensure_one()
        line = self.line_id
        if line.shared_cost_id.state != "split":
            raise UserError(_("Expenses can only be created on a split shared cost."))
        rounding = line.currency_id.rounding
        if float_compare(self.amount, 0.0, precision_rounding=rounding) <= 0:
            raise UserError(_("The amount must be greater than zero."))
        if float_compare(self.amount, line.remaining_amount, precision_rounding=rounding) > 0:
            raise UserError(_(
                "The amount (%(a).2f) is more than what is left of this share (%(r).2f).",
                a=self.amount, r=line.remaining_amount))
        expense = self.env["arcs.expense"].create({
            "name": self.description or _("New"),
            "grant_id": line.grant_id.id, "budget_line_id": line.budget_line_id.id,
            "account_id": line.account_id.id, "amount": self.amount, "date": self.date,
            "partner_id": self.partner_id.id,
            "shared_cost_id": line.shared_cost_id.id, "shared_cost_line_id": line.id,
        })
        return {
            "type": "ir.actions.act_window", "res_model": "arcs.expense",
            "res_id": expense.id, "view_mode": "form", "target": "current",
        }
