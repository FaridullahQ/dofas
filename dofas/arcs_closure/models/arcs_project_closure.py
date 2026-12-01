from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ArcsProjectClosure(models.Model):
    _name = "arcs.project.closure"
    _description = "Grant Closure"
    _inherit = ["arcs.approval.mixin", "mail.thread"]
    _order = "create_date desc"

    name = fields.Char(required=True, default=lambda s: _("New"), copy=False)
    grant_id = fields.Many2one("arcs.grant", required=True)
    company_id = fields.Many2one(related="grant_id.company_id", store=True)
    currency_id = fields.Many2one(related="grant_id.currency_id", store=True)
    all_expenses_posted = fields.Boolean(compute="_compute_checks", store=True)
    all_reports_approved = fields.Boolean(compute="_compute_checks", store=True)
    received_total = fields.Monetary(compute="_compute_balance", currency_field="currency_id")
    actual_total = fields.Monetary(compute="_compute_balance", currency_field="currency_id")
    remaining_balance = fields.Monetary(compute="_compute_balance", currency_field="currency_id")
    returned_amount = fields.Monetary(currency_field="currency_id",
                                      help="Unspent restricted funds returned to the donor.")
    state = fields.Selection(
        [("draft", "Draft"), ("verified", "Verified"), ("approved", "Approved")],
        default="draft", required=True, tracking=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "arcs.project.closure") or _("New")
        return super().create(vals_list)

    @api.depends("grant_id")
    def _compute_checks(self):
        Expense = self.env["arcs.expense"]
        Donor = self.env["arcs.donor.report"]
        for c in self:
            pending = Expense.search_count(
                [("grant_id", "=", c.grant_id.id), ("state", "in", ("submitted", "approved"))])
            c.all_expenses_posted = pending == 0
            unapproved = Donor.search_count(
                [("grant_id", "=", c.grant_id.id), ("state", "!=", "approved")])
            c.all_reports_approved = unapproved == 0

    @api.depends("grant_id")
    def _compute_balance(self):
        AAL = self.env["account.analytic.line"]
        for c in self:
            received = getattr(c.grant_id, "received_total", 0.0)
            actual = 0.0
            if c.grant_id.analytic_account_id:
                # Costs only: money received from the donor is posted to the
                # same analytic account as a positive line and must not be
                # netted against the spending.
                rows = AAL._read_group(
                    [("account_id", "=", c.grant_id.analytic_account_id.id),
                     ("amount", "<", 0)], [], ["amount:sum"])
                actual = -(rows[0][0] if rows and rows[0][0] else 0.0)
            c.received_total = received
            c.actual_total = actual
            c.remaining_balance = received - actual

    def action_verify(self):
        # The two checks are stored; refresh them against today's data so a
        # report approved or an expense posted since the record was created
        # is taken into account.
        self._compute_checks()
        for c in self:
            if not (c.all_expenses_posted and c.all_reports_approved):
                # Name the exact records in the way, so nobody has to hunt.
                lines = []
                expenses = self.env["arcs.expense"].search([
                    ("grant_id", "=", c.grant_id.id),
                    ("state", "in", ("submitted", "approved"))])
                for e in expenses:
                    lines.append(_("Expense %(n)s is %(s)s (must be Posted)",
                                   n=e.display_name, s=e.state))
                reports = self.env["arcs.donor.report"].search([
                    ("grant_id", "=", c.grant_id.id), ("state", "!=", "approved")])
                for r in reports:
                    lines.append(_("Donor report '%(n)s' is %(s)s (must be Approved)",
                                   n=r.display_name, s=r.state))
                raise UserError(_(
                    "Cannot verify closure of %(g)s:\n%(l)s",
                    g=c.grant_id.display_name, l="\n".join(lines)))
        return self._transition("verified", "verify")

    def action_approve(self):
        for c in self:
            if c.state != "verified":
                raise UserError(_("Only a verified closure can be approved."))
            # Returnable unspent balance applies to restricted grants.
            if c.grant_id.is_restricted and not c.returned_amount:
                c.returned_amount = max(c.remaining_balance, 0.0)
            if c.grant_id.state == "active":
                c.grant_id.action_close()
        return self._transition("approved", "approve")
