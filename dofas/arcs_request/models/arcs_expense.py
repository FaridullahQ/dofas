from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ArcsExpense(models.Model):
    _inherit = "arcs.expense"

    request_id = fields.Many2one(
        "arcs.spend.request", string="Acquisition", copy=False,
        domain="[('state', '=', 'approved')]",
        help="The approved acquisition this expense is the actual spend of. Picking it "
             "fills in the grant, budget line, amount, region / province, department, "
             "project, activity and supplier from the acquisition, and the expense then "
             "draws on the budget reserve the acquisition already holds instead of "
             "reserving again.")

    @api.onchange("request_id")
    def _onchange_request_id(self):
        """Pre-fill the expense from the picked acquisition - the same values
        the acquisition's own 'Create Expense' button passes in, so both ways
        of starting an expense give the same result. Everything stays editable.
        When the reserve was split across several budget lines, one expense
        cannot stand for it (one budget line each), so only the fields common
        to every line are filled and the user is told how to get one expense
        per line."""
        request = self.request_id
        if not request:
            return
        self.grant_id = request.grant_id
        self.zone_id = request.zone_id
        self.department_id = request.department_id
        self.project_id = request.project_id
        self.activity_id = request.activity_id
        self.partner_id = request.vendor_id
        lines = request._active_commitments().mapped("budget_line_id")
        if len(lines) > 1:
            self.budget_line_id = False
            self.amount = 0.0
            return {"warning": {
                "title": _("Reserve split across several budget lines"),
                "message": _(
                    "%(request)s reserved its amount on %(n)s budget lines, so one expense "
                    "cannot cover it. Use 'Create Expense' on the acquisition to get one "
                    "draft expense per budget line.", request=request.name, n=len(lines))}}
        self.budget_line_id = request.budget_line_id
        self.amount = request.approved_amount or request.estimated_amount

    def _matching_request_commitment(self):
        """The reserve on the acquisition that belongs to THIS expense's
        budget line. Looked up by budget line rather than assumed to be the
        request's single `commitment_id`, so this works the same whether the
        acquisition's approved amount was reserved on one line or split
        across several (one commitment per line, one expense per line -
        see arcs.spend.request._action_create_split_expenses)."""
        self.ensure_one()
        if not self.request_id:
            return self.env["arcs.commitment"]
        return self.request_id.commitment_ids.filtered(
            lambda c: c.state == "confirmed" and c.budget_line_id == self.budget_line_id)[:1]

    def action_approve(self):
        """If the expense comes from an approved request with a still-confirmed
        reserve on this expense's own budget line, adopt that commitment
        instead of reserving again; otherwise fall back to the standard
        self-reserve behaviour."""
        adopt = self.browse()
        for e in self:
            if not e.commitment_id and e._matching_request_commitment():
                adopt |= e
        for e in adopt:
            if e.state != "submitted":
                raise UserError(_("Only submitted expenses can be approved."))
            if e.grant_id.state != "active":
                raise UserError(_("Expenses can only be approved against an active grant."))
            e.commitment_id = e._matching_request_commitment().id
        if adopt:
            adopt._transition("approved", "approve")
        rest = self - adopt
        if rest:
            super(ArcsExpense, rest).action_approve()
        return True
