from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
import re

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-_/]{1,23}$")


class ArcsProject(models.Model):
    _name = "arcs.project"
    _description = "Project"
    _inherit = ["mail.thread", "arcs.reason.action.mixin", "arcs.reference.code.mixin"]
    _order = "code"

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(string="Project Code", copy=False, index=True, readonly=True,
                       help="Generated automatically when the project is first saved (PRJ-0001). It never changes afterwards.")
    program_id = fields.Many2one("arcs.program", string="Program")
    grant_id = fields.Many2one("arcs.grant", string="Grant", required=True, tracking=True)
    company_id = fields.Many2one(related="grant_id.company_id", store=True)
    manager_id = fields.Many2one("res.users", string="Project Manager")
    date_start = fields.Date(required=True)
    date_end = fields.Date(required=True)
    planned_cost = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="grant_id.currency_id", store=True)
    commitment_ids = fields.One2many("arcs.commitment", "project_id", string="Commitments")
    committed_amount = fields.Monetary(
        compute="_compute_amounts", store=True, currency_field="currency_id",
        help="Sum of confirmed reserves against this project (and its activities) - "
             "created when an acquisition linked to one of its activities is committed "
             "(Program/Project/Activity ceiling enforcement must be on in ARCS Settings "
             "for this to ever block anything).")
    actual_amount = fields.Monetary(
        compute="_compute_amounts", store=True, currency_field="currency_id",
        help="Sum of posted expenses linked to this project.")
    available_amount = fields.Monetary(
        compute="_compute_amounts", store=True, currency_field="currency_id",
        help="Planned Cost − Committed − Actual.")
    activity_count = fields.Integer(
        compute="_compute_activity_count",
        help="Number of activities under this project - backs the "
             "'Activities' smart button.")
    state = fields.Selection([("draft", "Draft"), ("active", "Active"), ("closed", "Closed")],
                             default="draft", tracking=True)
    component_ids = fields.One2many("arcs.project.component", "project_id", string="Components")
    activity_ids = fields.One2many("arcs.activity", "project_id", string="Activities")
    active = fields.Boolean(default=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("code"):
                code = self.env["ir.sequence"].next_by_code("arcs.project")
                while self.sudo().with_context(active_test=False).search_count([("code", "=", code)]):
                    code = self.env["ir.sequence"].next_by_code("arcs.project")  # already used by a hand-typed code
                vals["code"] = code
        return super().create(vals_list)

    _sql_constraints = [("code_uniq", "unique(code, company_id)",
                         "The Project Code must be unique per company.")]

    @api.constrains("date_start", "date_end", "grant_id", "program_id")
    def _check_dates(self):
        for p in self:
            if p.date_start and p.date_end and p.date_start > p.date_end:
                raise ValidationError(_("Project start date cannot be later than its end date."))
            pr = p.program_id
            if pr.date_start and pr.date_end and p.date_start and p.date_end:
                if p.date_start < pr.date_start or p.date_end > pr.date_end:
                    raise ValidationError(_(
                        "Project dates must fall within the program period (%(s)s to %(e)s).",
                        s=pr.date_start, e=pr.date_end))
            g = p.grant_id
            if g.date_start and g.date_end and p.date_start and p.date_end:
                if p.date_start < g.date_start or p.date_end > g.date_end:
                    raise ValidationError(_(
                        "Project dates must fall within the grant period (%(s)s to %(e)s).",
                        s=g.date_start, e=g.date_end))

    @api.depends("planned_cost", "commitment_ids.amount", "commitment_ids.state")
    def _compute_amounts(self):
        Expense = self.env["arcs.expense"]
        for p in self:
            committed = sum(p.commitment_ids.filtered(
                lambda c: c.state == "confirmed").mapped("amount"))
            actual = sum(Expense.search([
                ("project_id", "=", p.id), ("state", "=", "posted"),
            ]).mapped("amount"))
            p.committed_amount = committed
            p.actual_amount = actual
            p.available_amount = p.planned_cost - committed - actual

    def get_available_locked(self):
        self.ensure_one()
        self.env.cr.execute("SELECT id FROM arcs_project WHERE id = %s FOR UPDATE", (self.id,))
        self.invalidate_recordset(["committed_amount", "actual_amount", "available_amount"])
        return self.available_amount

    @api.depends("activity_ids")
    def _compute_activity_count(self):
        for p in self:
            p.activity_count = len(p.activity_ids)

    def action_view_activities(self):
        """Smart-button target: every Activity under this Project. Read-only
        navigation only - does not create, write, or touch any other model."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Activities"),
            "res_model": "arcs.activity",
            "view_mode": "tree,form",
            "domain": [("project_id", "=", self.id)],
            "context": {"default_project_id": self.id},
        }

    def action_view_program(self):
        """Smart-button target: the single parent Program this project rolls
        up to. Only ever called when program_id is set (button is hidden
        otherwise); read-only navigation only."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Program"),
            "res_model": "arcs.program",
            "res_id": self.program_id.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.onchange("program_id")
    def _onchange_program_id(self):
        if self.program_id:
            if not self.planned_cost:
                self.planned_cost = max(
                    self._program_remaining_for_planning(self.program_id), 0.0)
            # Grant is selected once, at the Program - a project placed under
            # a program that already has one just inherits it, no reselection
            # needed. Only fills an empty Grant; never overrides a Grant the
            # user already deliberately picked (e.g. a standalone project, or
            # a program that intentionally spans several grants).
            if self.program_id.grant_id and not self.grant_id:
                self.grant_id = self.program_id.grant_id

    def _program_remaining_for_planning(self, program):
        """How much of `program`'s own Planned Cost (company currency,
        converted to THIS project's own currency for direct comparison) is
        still unclaimed by OTHER projects already planned under it -
        mirrors arcs.program._budget_line_remaining_for_planning() one
        level down, same reasoning: several projects sharing one program
        can never together plan more than the program actually has.

        Excludes this project's OWN prior claim (via `self._origin`, safe
        to call from an onchange on an unsaved record too)."""
        self.ensure_one()
        if not program:
            return 0.0
        domain = [("program_id", "=", program.id)]
        if self._origin.id:
            domain.append(("id", "!=", self._origin.id))
        others = self.env["arcs.project"].search(domain)
        others_planned = sum(
            program._to_company_currency(o.planned_cost, o.currency_id) for o in others)
        remaining_company_ccy = program.planned_cost - others_planned  # company currency

        company = self.company_id or self.env.company
        if self.currency_id and company.currency_id and self.currency_id != company.currency_id:
            return company.currency_id._convert(
                remaining_company_ccy, self.currency_id, company,
                fields.Date.context_today(self))
        return remaining_company_ccy

    @api.constrains("code")
    def _check_code_format(self):
        for r in self.filtered("code"):
            if not CODE_RE.match(r.code.strip()):
                raise ValidationError(_(
                    "Invalid project code '%(code)s'.\n\n"
                    "Use 2-24 characters - letters, digits, dash, underscore or slash - "
                    "starting with a letter or digit. Example: HEALTH-001.",
                    code=r.code))

    @api.constrains("planned_cost")
    def _check_planned_cost_non_negative(self):
        for p in self:
            if p.planned_cost < 0:
                raise ValidationError(_("Planned Cost cannot be negative."))

    @api.constrains("planned_cost", "program_id")
    def _check_planned_within_program(self):
        for p in self.filtered("program_id"):
            program = p.program_id
            remaining = p._program_remaining_for_planning(program)
            if float_compare(p.planned_cost, remaining,
                             precision_rounding=p.currency_id.rounding) > 0:
                raise ValidationError(_(
                    "Planned Cost exceeds what's still available under Program "
                    "'%(prog)s' once other projects' own Planned Cost is taken into "
                    "account: %(remaining).2f %(cur)s remains for this one to plan "
                    "against.") % {
                    "prog": program.name, "remaining": remaining,
                    "cur": p.currency_id.name or ""})

    @api.constrains("planned_cost")
    def _check_children_still_fit(self):
        for p in self:
            total_children = sum(a.planned_cost for a in p.activity_ids)
            if float_compare(total_children, p.planned_cost,
                             precision_rounding=p.currency_id.rounding) > 0:
                raise ValidationError(_(
                    "Cannot set this Project's Planned Cost to %(new).2f %(cur)s - "
                    "its activities already total %(total).2f %(cur)s planned "
                    "between them. Reduce the activity/activities first.") % {
                    "new": p.planned_cost, "cur": p.currency_id.name or "",
                    "total": total_children})

    def action_activate(self):
        for p in self:
            if p.state != "draft":
                raise UserError(_("Only draft projects can be activated."))
            if p.planned_cost <= 0:
                raise UserError(_(
                    "'%(name)s' cannot be activated with a Planned Cost of zero. "
                    "Set a Planned Cost first.", name=p.name))
        self.write({"state": "active"})

    def action_close(self):
        blocked = self.browse()
        for p in self:
            if p.state != "active":
                raise UserError(_("Only active projects can be closed."))
            if p.activity_ids.filtered(lambda a: a.state != "closed"):
                blocked = p
                break
        if blocked:
            return blocked._open_close_wizard()
        self.write({"state": "closed"})

    def _open_close_wizard(self):
        self.ensure_one()
        blockers = self.activity_ids.filtered(lambda a: a.state != "closed")
        wiz = self.env["arcs.lifecycle.close.wizard"].create({
            "res_model": self._name,
            "res_id": self.id,
            "record_name": self.display_name,
            "child_label": _("activities"),
            "blocker_count": len(blockers),
            "blockers": "\n".join("• %s" % n for n in blockers.mapped("name")),
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Cannot close yet"),
            "res_model": "arcs.lifecycle.close.wizard",
            "res_id": wiz.id,
            "view_mode": "form",
            "target": "new",
        }

    def _force_close(self):
        for p in self:
            p.activity_ids.filtered(lambda a: a.state != "closed").write({"state": "closed"})
            p.write({"state": "closed"})

    def action_reset_draft(self, reason=False):
        self.write({"state": "draft"})
        if reason:
            self.message_post(body=_("Reason: %s") % reason)


class ArcsProjectComponent(models.Model):
    _name = "arcs.project.component"
    _description = "Project Component"
    _order = "project_id, name"

    name = fields.Char(required=True)
    project_id = fields.Many2one("arcs.project", required=True, ondelete="cascade", index=True)
    activity_ids = fields.One2many("arcs.activity", "component_id", string="Activities")
