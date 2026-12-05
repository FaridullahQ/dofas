from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ArcsDonorReport(models.Model):
    _inherit = "arcs.donor.report"

    project_ids = fields.Many2many(
        "arcs.project", "arcs_donor_report_project_rel", "report_id", "project_id",
        string="Projects", domain="[('grant_id', '=', grant_id)]",
        help="Optional. Pick the project(s) this report covers and 'Total Actual' "
             "is calculated for them only. Leave empty for a report covering the "
             "whole grant.")

    @api.onchange("grant_id")
    def _onchange_grant_id_projects(self):
        """Projects belong to one grant: drop the selection when the grant changes."""
        self.project_ids = self.project_ids.filtered(lambda p: p.grant_id == self.grant_id)

    @api.constrains("grant_id", "project_ids")
    def _check_projects_in_grant(self):
        for r in self.filtered("project_ids"):
            wrong = r.project_ids.filtered(lambda p: p.grant_id != r.grant_id)
            if wrong:
                raise ValidationError(_(
                    "Project(s) %(p)s do not belong to grant '%(g)s'.",
                    p=", ".join(wrong.mapped("display_name")), g=r.grant_id.display_name))

    def _projects_posted_spent(self):
        """Posted expenses of the selected projects. An expense counts when its own
        Project is selected, or when its Activity belongs to a selected project
        (an expense may carry an Activity without a Project)."""
        self.ensure_one()
        rows = self.env["arcs.expense"].sudo()._read_group(
            [("grant_id", "=", self.grant_id.id), ("state", "=", "posted"),
             "|", ("project_id", "in", self.project_ids.ids),
             ("activity_id.project_id", "in", self.project_ids.ids)],
            [], ["amount:sum"])
        return rows[0][0] if rows and rows[0][0] else 0.0

    @api.depends("grant_id", "project_ids")
    def _compute_totals(self):
        # No project picked: the grant's posted expenses (base behaviour).
        super()._compute_totals()
        for r in self.filtered("project_ids"):
            r.total_actual = r._projects_posted_spent()

    def report_scope_label(self):
        self.ensure_one()
        if self.project_ids:
            return _("Projects: %s", ", ".join(self.project_ids.mapped("name")))
        return _("Whole grant")
