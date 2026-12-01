from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class ArcsExpense(models.Model):
    _inherit = "arcs.expense"

    shared_cost_id = fields.Many2one(
        "arcs.multi.donor.shared.cost", string="Multi-Donor Shared Cost",
        readonly=True, copy=False, index=True,
        help="The Multi-Donor shared cost this expense spends from.")
    shared_cost_line_id = fields.Many2one(
        "arcs.multi.donor.shared.cost.line", string="Shared Cost Share",
        readonly=True, copy=False, index=True, ondelete="restrict",
        help="The split line (this grant's share) this expense spends from.")

    # ------------------------------------------------- shared-cost draw-down
    def action_approve(self):
        for e in self.filtered(lambda x: x.state == "submitted" and x.shared_cost_line_id):
            e._draw_down_shared_share()
        return super().action_approve()

    def _draw_down_shared_share(self):
        """The share was reserved at Split. Approving an expense moves that
        amount out of the shared reservation (the normal approval then
        reserves it again for this expense), so the budget line is never
        double-counted and never over-spent."""
        self.ensure_one()
        pool = self.shared_cost_line_id.commitment_id
        if not pool or pool.state != "confirmed":
            if self.shared_cost_line_id.shared_cost_id.pooled:
                raise UserError(_(
                    "The shared cost %s is closed or cancelled; this expense can no "
                    "longer be approved.") % self.shared_cost_id.name)
            return  # shared cost split before reservations existed
        self.budget_line_id.sudo().get_available_locked()  # row lock
        if float_compare(self.amount, pool.amount,
                         precision_rounding=self.currency_id.rounding) > 0:
            raise UserError(_(
                "This expense (%(a).2f) is more than what is left of the shared "
                "reservation (%(r).2f).", a=self.amount, r=pool.amount))
        self._move_pool(pool, -self.amount)

    def _move_pool(self, pool, delta):
        new_amount = pool.amount + delta
        ratio = (new_amount / pool.amount) if pool.amount else 0.0
        pool.sudo().write({
            "amount": new_amount,
            "company_amount": pool.company_currency_id.round(pool.company_amount * ratio),
        })

    def _release(self):
        # An approved expense going back (reject / cancel) returns its amount
        # to the shared reservation, exactly mirroring the draw-down.
        for e in self.filtered(lambda x: x.state == "approved" and x.shared_cost_line_id):
            pool = e.shared_cost_line_id.commitment_id
            if pool and pool.state == "confirmed":
                e._move_pool(pool, e.amount)
        return super()._release()

    # --------------------------------------------- funds received before post
    def action_post(self):
        for e in self:
            if e.state == "approved" and e.grant_id.funding_model == "multi_donor":
                e._check_funds_received()
            super(ArcsExpense, e).action_post()
        return True

    def _check_funds_received(self):
        """Multi-Donor rule: an expense cannot be posted - even if approved -
        when the donor money actually received (posted receipts) minus what
        was already posted is less than this expense."""
        self.ensure_one()
        grant = self.grant_id
        spent = sum(self.env["arcs.expense"].search([
            ("grant_id", "=", grant.id), ("state", "=", "posted")]).mapped("amount"))
        available = grant.received_total - spent
        if float_compare(self.amount, available, precision_rounding=self.currency_id.rounding) > 0:
            raise UserError(_(
                "Cannot post: the funds received for grant '%(g)s' do not cover this expense.\n"
                "Received: %(r).2f - already posted: %(s).2f = available %(a).2f; "
                "this expense: %(e).2f.\nRecord the donor's receipt first.",
                g=grant.display_name, r=grant.received_total, s=spent,
                a=available, e=self.amount))
