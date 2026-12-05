from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ArcsDonorReport(models.Model):
    _inherit = "arcs.donor.report"

    donor_feedback_state = fields.Selection(
        [("pending", "Pending"), ("approved", "Approved"),
         ("clarification_requested", "Clarification Requested"), ("rejected", "Rejected")],
        default="pending", required=True, tracking=True,
        help="What the donor actually said back after receiving this report - "
             "separate from the state above, which tracks ARC's own internal "
             "review before the report is even sent.")
    donor_feedback_date = fields.Date()
    donor_feedback_notes = fields.Text()

    @api.onchange("donor_feedback_state")
    def _onchange_donor_feedback_state(self):
        """Stamp the day the donor answered, unless the user already set it."""
        if self.donor_feedback_state != "pending" and not self.donor_feedback_date:
            self.donor_feedback_date = fields.Date.context_today(self)

    def report_compliance(self):
        """The printed Compliance section reports the signed agreement as
        'attached' from the grant's loose attachments. For a restricted grant
        the signed document now lives on its active Agreement Version, so
        count that instead of printing 'No' for a fully documented grant."""
        data = super().report_compliance()
        grant = self.grant_id
        if grant.is_restricted and grant.current_agreement_id:
            data["agreement_attached"] = True
            data["attachment_count"] += grant.current_agreement_id.attachment_count
        return data

    def action_submit(self):
        res = super().action_submit()
        for r in self:
            r.grant_id._governance_create_verifications("report_submission", r)
        return res

    def action_approve(self):
        """A report is approved only once the donor has accepted it."""
        label = dict(self._fields["donor_feedback_state"].selection)
        for r in self:
            if r.donor_feedback_state != "approved":
                raise UserError(_(
                    "Report '%(r)s' cannot be approved yet: the Donor Feedback State must "
                    "be Approved first (currently: %(s)s). Record the donor's answer in the "
                    "Donor Feedback section, then approve.",
                    r=r.display_name, s=label.get(r.donor_feedback_state)))
        return super().action_approve()

    def action_review(self):
        for r in self:
            r.grant_id._governance_check_gate("report_submission", r)
        return super().action_review()
