from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

FUNDING_MODELS = [
    ("unrestricted", "Unrestricted Donation"),
    ("grant_based", "Grant Based"),
    ("earmarked", "Earmarked"),
    ("multi_donor", "Multi-Donor Project"),
    ("donor_multi_project", "One Donor, Multiple Projects"),
    ("reimbursement", "Reimbursement"),
    ("revolving_fund", "Revolving Fund"),
]


class ArcsGrant(models.Model):
    _name = "arcs.grant"
    _description = "Grant / Donor Agreement"
    _inherit = ["arcs.approval.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "grant_number desc, id desc"

    name = fields.Char(string="Title", required=True, tracking=True,
                       help="Descriptive title of the grant.")
    grant_number = fields.Char(string="Grant Number", copy=False,
                               index=True, tracking=True, readonly=True,
                               help="Generated automatically when the grant is first saved: "
                                    "GRNT-<donor code>-<agreement number>-<running number>. "
                                    "Example: GRNT-UNDP-AG-2026-014-001. It never changes afterwards.")
    agreement_number = fields.Char(string="Agreement Number", copy=False,
                                   help="Reference of the signed agreement. Required when the grant is "
                                        "created because it is part of the Grant Number.")
    additional_notes = fields.Text(
        string="Additional Notes", copy=False,
        help="Free internal notes about this grant. Locked once the grant is closed or cancelled.")
    donor_id = fields.Many2one("arcs.donor", string="Donor", required=True, tracking=True,
                               domain="[('active','=',True)]")
    funding_model = fields.Selection(
        FUNDING_MODELS,
        string="Funding Model",
        required=True,
        default="grant_based",
        help="""
    Choose the donor funding model:

    - Unrestricted Donation → Flexible funds, can be used anywhere.
    - Grant Based → Project-specific funds, with reporting rules.
    - Earmarked → Tagged money, reserved for a particular activity.
    - Multi-Donor Project → Several donors pool resources together.
    - One Donor, Multiple Projects → One donor funds different initiatives.
    - Reimbursement → Spend first, then get refunded later.
    - Revolving Fund → Self-sustaining pool, reused continuously (e.g. loan repayments).
    """
    )
    is_restricted = fields.Boolean(compute="_compute_is_restricted", store=True,
                                   help="Funds tied to this grant are restricted.")
    company_id = fields.Many2one("res.company", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one("res.currency", string="Grant Currency", required=True,
                                  tracking=True,
                                  default=lambda self: self.env.company.currency_id)
    date_start = fields.Date(string="Start Date", required=True, tracking=True)
    date_end = fields.Date(string="End Date", required=True, tracking=True)
    approved_amount = fields.Monetary(string="Approved Amount", currency_field="currency_id",
                                      tracking=True, help="Enter approved budget amount")
    reporting_frequency = fields.Selection(
        [("monthly", "Monthly"), ("quarterly", "Quarterly"),
         ("semiannual", "Semi-annual"), ("annual", "Annual"), ("final", "Final only")],
        string="Reporting Frequency", default="quarterly")
    analytic_account_id = fields.Many2one("account.analytic.account", string="Analytic Account",
                                          readonly=True, copy=False, ondelete="restrict")
    state = fields.Selection(
        [("draft", "Draft"), ("review", "Review"), ("approved", "Approved"),
         ("active", "Active"), ("closed", "Closed"), ("cancelled", "Cancelled")],
        default="draft", required=True, tracking=True, copy=False)
    active = fields.Boolean(default=True)

    attachment_ids = fields.One2many(
        "ir.attachment", "res_id", string="Documents", auto_join=True,
        domain=[("res_model", "=", "arcs.grant")],
        help="Files attached to this grant (e.g. the signed agreement). "
             "Add files through the chatter; they appear here.")

    _sql_constraints = [
        ("grant_number_uniq", "unique(grant_number, company_id)",
         "The Grant Number must be unique within a company."),
        ("agreement_number_uniq", "unique(agreement_number, company_id)",
         "The Agreement Number must be unique within a company."),
        ("approved_amount_non_negative", "CHECK(approved_amount >= 0)",
         "The Approved Amount cannot be negative."),
    ]

    @api.depends("funding_model")
    def _compute_is_restricted(self):
        for g in self:
            g.is_restricted = g.funding_model != "unrestricted"

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for g in self.filtered(lambda r: r.date_start and r.date_end):
            if g.date_start > g.date_end:
                raise ValidationError(_("The grant start date cannot be later than the end date."))

    @api.constrains("donor_id")
    def _check_donor_active(self):
        for g in self:
            if g.donor_id and not g.donor_id.active:
                raise ValidationError(_("The selected donor is archived and cannot be used."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("grant_number"):
                vals["grant_number"] = self._next_grant_number(
                    self.env["arcs.donor"].browse(vals.get("donor_id")),
                    vals.get("agreement_number"))
        grants = super().create(vals_list)
        for g in grants:
            g._ensure_analytic_account()
        return grants

    @api.model
    def _next_grant_number(self, donor, agreement_number):
        """GRNT-<donor code>-<agreement number>-<running number>. The running
        number counts ALL grants of the donor (001, 002, 003...), so it keeps
        growing even though every grant has its own agreement number."""
        agreement = (agreement_number or "").strip()
        if not donor or not agreement:
            raise UserError(_("Enter the Donor and the Agreement Number: the Grant Number is built from them."))
        code = "arcs.grant.number.donor.%s" % donor.id
        Seq = self.env["ir.sequence"].sudo()
        seq = Seq.search([("code", "=", code)], limit=1) or Seq.create({
            "name": "Grant Number running no. %s" % donor.code, "code": code,
            "prefix": "", "padding": 3, "company_id": False})
        taken = {
            g.grant_number.rsplit("-", 1)[-1]
            for g in self.sudo().with_context(active_test=False).search(
                [("donor_id", "=", donor.id), ("grant_number", "=like", "GRNT-%")])}
        running = seq.next_by_id()
        while running in taken:  # numbers already used by earlier grants of this donor
            running = seq.next_by_id()
        return "GRNT-%s-%s-%s" % (donor.code, agreement, running)

    def _ensure_analytic_account(self):
        self.ensure_one()
        if self.analytic_account_id:
            return
        plan = self.company_id.arcs_default_analytic_plan_id
        if not plan:
            raise UserError(_("Configure a Default Grant Analytic Plan in ARCS Settings before creating grants."))
        self.analytic_account_id = self.env["account.analytic.account"].create({
            "name": "%s - %s" % (self.grant_number, self.name),
            "plan_id": plan.id,
            "company_id": self.company_id.id,
            "partner_id": self.donor_id.partner_id.id or False,
        }).id

    # Workflow: Draft -> Review -> Approved -> Active -> Closed
    def action_submit(self):
        for g in self:
            if g.state != "draft":
                raise UserError(_("Only draft grants can be submitted for review."))
        return self._transition("review", "submit")

    def action_approve(self):
        for g in self:
            if g.state != "review":
                raise UserError(_("Only grants in review can be approved."))
            if float_compare(g.approved_amount, 0.0, precision_rounding=g.currency_id.rounding) <= 0:
                raise UserError(_("The approved amount must be greater than zero before approval."))
        return self._transition("approved", "approve")

    def action_activate(self):
        for g in self:
            if g.state != "approved":
                raise UserError(_("Only approved grants can be activated."))
        return self._transition("active", "activate")

    def action_reject(self, reason=False):
        for g in self:
            if g.state not in ("review", "approved"):
                raise UserError(_("This grant cannot be rejected in its current state."))
        return self._transition("draft", "reject", comment=reason)

    def action_close(self):
        for g in self:
            if g.state != "active":
                raise UserError(_("Only active grants can be closed."))
            g._funding_model_check_closure_allowed()
        return self._transition("closed", "close")

    # ------------------------------------------------------------------
    # Funding-model extension hooks
    #
    # These are deliberately neutral, model-agnostic extension points, not
    # revolving-fund-specific code: a funding-model add-on module (e.g.
    # arcs_fund_revolving) overrides one or both, checks its own
    # funding_model value, and falls back to super() for every other model.
    # This keeps funding-model-specific conditionals out of arcs_grant and
    # arcs_expense entirely - core only ever calls these two hooks once,
    # from one place each, and never needs editing again as new funding
    # models are added as separate modules.
    # ------------------------------------------------------------------
    def _funding_model_check_expense_availability(self, expense):
        """Called by arcs_expense.action_approve() for every expense before
        the budget-line hard stop. Default: no extra restriction. A
        funding-model module may raise a UserError here to block approval
        (e.g. a Revolving Fund cycle's per-tranche cash ceiling)."""
        self.ensure_one()
        return True

    def _funding_model_check_closure_allowed(self):
        """Called by action_close() above before an active grant is closed.
        Default: always allowed. A funding-model module may raise a
        UserError here to keep a grant open until its own workflow (e.g. an
        open Revolving Fund cycle) is properly closed first."""
        self.ensure_one()
        return True

    def action_reopen(self):
        for g in self:
            if g.state != "closed":
                raise UserError(_("Only closed grants can be reopened."))
        return self._transition("active", "reopen")

    def action_cancel(self, reason=False):
        return self._transition("cancelled", "cancel", comment=reason)
