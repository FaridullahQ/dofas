from odoo import api, fields, models


class ArcsGrant(models.Model):
    _inherit = "arcs.grant"

    enforce_cash_availability = fields.Boolean(
        string="Enforce Cash Availability", default=False,
        help="If set, an expense cannot be approved or posted when the funds received minus the "
             "expenses already posted do not cover it. Switched on automatically for new "
             "Earmarked and Grant Based grants; existing grants keep their current setting.")
    fund_receipt_ids = fields.One2many("arcs.fund.receipt", "grant_id", string="Fund Receipts")
    received_total = fields.Monetary(compute="_compute_fund", currency_field="currency_id",
                                     string="Funds Received")

    @api.depends("fund_receipt_ids.amount", "fund_receipt_ids.state")
    def _compute_fund(self):
        Receipt = self.env["arcs.fund.receipt"]
        data = {}
        if self.ids:
            rows = Receipt._read_group(
                [("grant_id", "in", self.ids), ("state", "=", "posted")],
                ["grant_id"], ["amount:sum"])
            data = {g.id: amt for g, amt in rows}
        for grant in self:
            grant.received_total = data.get(grant.id, 0.0)

    @api.onchange("funding_model")
    def _onchange_funding_model_cash(self):
        if not self._origin.id:  # only while the grant is being created
            self.enforce_cash_availability = self.funding_model in ("earmarked", "grant_based")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "enforce_cash_availability" not in vals and \
                    vals.get("funding_model", "grant_based") in ("earmarked", "grant_based"):
                vals["enforce_cash_availability"] = True
        return super().create(vals_list)

    def posted_spent_total(self):
        """What the grant has really spent: the POSTED expenses only.

        Receipts, advance lock/issue entries and liquidation entries also post
        analytic lines on the grant's analytic account, so adding up that
        account over-counts (an advance is spent when its expense is posted,
        not when the cash leaves). Every 'spent' figure uses this method."""
        self.ensure_one()
        if "arcs.expense" not in self.env:
            return 0.0
        rows = self.env["arcs.expense"].sudo()._read_group(
            [("grant_id", "=", self.id), ("state", "=", "posted")], [], ["amount:sum"])
        return rows[0][0] if rows and rows[0][0] else 0.0

    def available_cash(self):
        """Funds received minus the posted expenses."""
        self.ensure_one()
        return self.received_total - self.posted_spent_total()
