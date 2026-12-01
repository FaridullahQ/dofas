from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ArcsAdvance(models.Model):
    _inherit = "arcs.advance"

    # Optional link to the acquisition this advance pays for. Created
    # automatically by an acquisition's 'Disburse Advance' button, or picked
    # here by hand on a Draft advance - which then fills in the rest of the
    # form from the acquisition. arcs_advance itself knows nothing about
    # acquisitions; everything acquisition-specific lives in this module.
    spend_request_id = fields.Many2one(
        "arcs.spend.request", string="Acquisition", copy=False, index=True,
        tracking=True,
        domain="[('state', '=', 'approved'), ('advance_id', '=', False)]",
        help="Optional. Pick an Approved acquisition that has no advance yet and the "
             "Employee, Grant, Budget Line, Project, Activity, Amount and Reference "
             "are filled in from it automatically. Leave empty for an advance that "
             "is not tied to an acquisition.")

    @api.constrains("spend_request_id", "state")
    def _check_spend_request(self):
        for a in self.filtered("spend_request_id"):
            if a.state == "cancelled":
                continue
            if a.spend_request_id.state != "approved":
                raise ValidationError(_(
                    "Acquisition '%s' must be Approved before an advance can be "
                    "linked to it.") % a.spend_request_id.name)
            other = self.search([
                ("spend_request_id", "=", a.spend_request_id.id),
                ("state", "!=", "cancelled"), ("id", "!=", a.id)], limit=1)
            if other:
                raise ValidationError(_(
                    "Acquisition '%(req)s' already has an advance (%(adv)s).",
                    req=a.spend_request_id.name, adv=other.name))

    @api.onchange("spend_request_id")
    def _onchange_spend_request_id(self):
        """Fill the whole form from the picked acquisition - the same values
        the acquisition's own 'Disburse Advance' button would use."""
        request = self.spend_request_id
        if not request:
            return
        self.advance_type = "employee"
        self.zone_id = False
        self.employee_id = request.requested_by
        self.grant_id = request.grant_id
        self.budget_line_id = request.budget_line_id
        self.project_id = request.project_id
        self.activity_id = request.activity_id
        self.currency_id = request.currency_id or self.currency_id
        self.amount = request.approved_amount or request.estimated_amount
        self.reference = request.name
        self.allow_over_liquidation = True
        if request.note and not self.note:
            self.note = request.note
        # Holder and debtor Partner come from the employee, exactly as when
        # the Employee is picked by hand. Setting a field inside an onchange
        # does not fire the other field's onchange, so call it explicitly.
        if request.requested_by:
            return self._onchange_employee()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._link_back_to_request()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "spend_request_id" in vals:
            self._link_back_to_request()
        return res

    def _link_back_to_request(self):
        """Keep the acquisition's own forward reference in step, so its
        'Employee Advance' section and smart links work for an advance that
        was created from this side."""
        for a in self.filtered(lambda x: x.spend_request_id and x.state != "cancelled"):
            if not a.spend_request_id.advance_id:
                a.spend_request_id.advance_id = a.id

    def _voucher_extra_details(self):
        details = super()._voucher_extra_details()
        if self.spend_request_id:
            details.insert(0, (_("Acquisition"), self.spend_request_id.name))
        return details
