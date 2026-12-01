from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ArcsExpense(models.Model):
    _inherit = "arcs.expense"

    # Set only by the Operating Expenses menu (default_is_operating in its
    # action context). Every other expense keeps it False, so none of the
    # behaviour below ever applies to them.
    is_operating = fields.Boolean(
        string="Operating Expense", default=False, index=True,
        help="Entered through the Operating Expenses form.")

    # --- Requesting unit (mirrors the Acquisition Request form) ---
    requested_by = fields.Many2one(
        "hr.employee", string="Requested By", tracking=True, index=True,
        help="The employee this expense is for. Once set, Region, Province, Department, "
             "Department Manager and Budget Holder fill in from that employee's HR "
             "department - all still editable afterwards.")
    requested_by_employee_code = fields.Char(
        related="requested_by.employee_code", string="Employee Code", readonly=True)
    region_id = fields.Many2one(
        "arcs.zone", string="Region", domain="[('kind', '=', 'zone')]")
    department_manager_id = fields.Many2one("hr.employee", string="Department Manager")
    budget_holder_id = fields.Many2one("res.users", string="Budget Holder")

    # --- Activity / Project / Program (project_id and activity_id already exist) ---
    program_id = fields.Many2one("arcs.program", string="Program")
    program_currency_id = fields.Many2one(related="program_id.currency_id", readonly=True)
    program_planned_cost = fields.Monetary(
        related="program_id.planned_cost", currency_field="program_currency_id", readonly=True)
    program_available_amount = fields.Monetary(
        related="program_id.available_amount", currency_field="program_currency_id", readonly=True)
    project_planned_cost = fields.Monetary(
        related="project_id.planned_cost", currency_field="currency_id", readonly=True)
    project_available_amount = fields.Monetary(
        related="project_id.available_amount", currency_field="currency_id", readonly=True)
    activity_planned_cost = fields.Monetary(
        related="activity_id.planned_cost", currency_field="currency_id", readonly=True)
    activity_available_amount = fields.Monetary(
        related="activity_id.available_amount", currency_field="currency_id", readonly=True)

    # --- Expense details ---
    description = fields.Text(string="Expense Description")
    period_from = fields.Date(string="Period From")
    period_to = fields.Date(string="Period To")
    quantity = fields.Float(digits=(16, 2))
    show_quantity_rate = fields.Boolean(related="expense_type_id.show_quantity_rate")
    show_period = fields.Boolean(related="expense_type_id.show_period")
    show_persons = fields.Boolean(related="expense_type_id.show_persons")
    show_supplier = fields.Boolean(related="expense_type_id.show_supplier")
    persons = fields.Integer(
        string="Number of Persons", default=1,
        help="Multiplied into the amount for types that use it (Per Diem, Accommodation).")
    quantity_unit = fields.Char(
        related="expense_type_id.quantity_unit", string="Unit", readonly=True)
    unit_rate = fields.Monetary(string="Unit Rate", currency_field="currency_id")
    attachment_count = fields.Integer(string="Attachments", compute="_compute_attachment_count")

    def _compute_attachment_count(self):
        Attachment = self.env["ir.attachment"]
        for e in self:
            e.attachment_count = Attachment.search_count(
                [("res_model", "=", "arcs.expense"), ("res_id", "=", e.id)]
            ) if isinstance(e.id, int) else 0

    # ------------------------------------------------------------ defaults
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if (self.env.context.get("default_is_operating") and "requested_by" in fields_list
                and not res.get("requested_by") and self.env.user.employee_id):
            res["requested_by"] = self.env.user.employee_id.id
        return res

    # ------------------------------------------------------------ constraints
    @api.constrains("period_from", "period_to")
    def _check_period(self):
        for e in self:
            if e.period_from and e.period_to and e.period_from > e.period_to:
                raise ValidationError(_("The period end date cannot be before its start date."))

    @api.constrains("quantity", "unit_rate", "persons")
    def _check_quantity_rate(self):
        for e in self:
            if e.quantity < 0 or e.unit_rate < 0 or e.persons < 0:
                raise ValidationError(_("Quantity, Unit Rate and Number of Persons cannot be negative."))

    # ------------------------------------------------------------ auto-fill
    # Every onchange below is a no-op unless is_operating is set, so the
    # standard expense form is never affected. All filled values stay editable.
    @api.onchange("requested_by")
    def _onchange_requested_by_unit(self):
        if not self.is_operating or not self.requested_by:
            return
        department = self.requested_by.department_id
        if not department:
            return
        self.department_id = department
        province = department.zone_id
        if province:
            self.zone_id = province
            self.region_id = province.parent_id
            holder = province._pick_budget_holder(self.env.user)
            if holder:
                self.budget_holder_id = holder
        if department.manager_id:
            self.department_manager_id = department.manager_id

    @api.onchange("region_id")
    def _onchange_region_unit(self):
        if self.is_operating and self.zone_id and self.zone_id.parent_id != self.region_id:
            self.zone_id = False

    @api.onchange("zone_id")
    def _onchange_zone_unit(self):
        if not self.is_operating:
            return
        if self.zone_id:
            holder = self.zone_id._pick_budget_holder(self.env.user)
            if holder:
                self.budget_holder_id = holder
            if not self.region_id:
                self.region_id = self.zone_id.parent_id
        if (self.department_id and self.department_id.zone_id and self.zone_id
                and self.department_id.zone_id != self.zone_id):
            self.department_id = False

    @api.onchange("program_id")
    def _onchange_program_unit(self):
        if not self.is_operating:
            return
        if self.program_id and self.project_id and self.project_id.program_id != self.program_id:
            self.project_id = False
            self.activity_id = False
        if self.program_id and not self.budget_line_id and self.program_id.budget_line_id:
            self.budget_line_id = self.program_id.budget_line_id

    @api.onchange("project_id")
    def _onchange_project_unit(self):
        if not self.is_operating:
            return
        if self.activity_id and self.activity_id.project_id != self.project_id:
            self.activity_id = False
        if self.project_id and self.project_id.program_id and not self.program_id:
            self.program_id = self.project_id.program_id
        if self.project_id and not self.grant_id:
            self.grant_id = self.project_id.grant_id
        if self.project_id and not self.budget_line_id:
            program = self.project_id.program_id
            if (program and program.budget_line_id
                    and program.budget_line_id.grant_id == self.project_id.grant_id):
                self.budget_line_id = program.budget_line_id

    @api.onchange("activity_id")
    def _onchange_activity_unit(self):
        if not self.is_operating or not self.activity_id:
            return
        project = self.activity_id.project_id
        if project and self.project_id != project:
            self.project_id = project
        if project.program_id and self.program_id != project.program_id:
            self.program_id = project.program_id
        if project and not self.grant_id:
            self.grant_id = project.grant_id

    @api.onchange("budget_line_id")
    def _onchange_budget_line_unit(self):
        """Only clears Project/Activity when they no longer belong to the new
        Budget Line's grant - never wipes a pick that the cascade above made."""
        if (self.is_operating and self.project_id and self.budget_line_id
                and self.project_id.grant_id != self.budget_line_id.grant_id):
            self.project_id = False
            self.activity_id = False

    @api.onchange("expense_type_id")
    def _onchange_expense_type_unit(self):
        """Values typed into fields the new type does not use are cleared, so
        a hidden Quantity/Rate or Period never lingers on the record."""
        if not self.is_operating:
            return
        if not self.show_quantity_rate:
            self.quantity = 0.0
            self.unit_rate = 0.0
        if not self.show_period:
            self.period_from = False
            self.period_to = False
        if not self.show_persons:
            self.persons = 1
        if not self.show_supplier:
            self.partner_id = False

    @api.onchange("quantity", "unit_rate", "persons")
    def _onchange_quantity_rate(self):
        if self.is_operating and self.quantity and self.unit_rate:
            total = self.quantity * self.unit_rate
            if self.show_persons:
                total *= (self.persons or 1)
            self.amount = self.currency_id.round(total) if self.currency_id else total

    # ------------------------------------------------------------ workflow
    def action_submit(self):
        for e in self.filtered(lambda r: r.is_operating and r.state == "draft"):
            if not e.expense_type_id:
                raise UserError(_("Select the Expense Type before submitting this expense."))
            if not (e.description or "").strip():
                raise UserError(_("Enter the Expense Description before submitting this expense."))
            e._check_type_required_fields()
            if not e.attachment_count:
                raise UserError(_(
                    "Attach at least one supporting document (use the chatter) before "
                    "submitting expense '%s'.", e.name))
        return super().action_submit()

    def _check_type_required_fields(self):
        """The fields the chosen type shows are the ones it needs: they must be
        filled before the expense is submitted."""
        self.ensure_one()
        type_name = self.expense_type_id.name
        if self.show_quantity_rate and (self.quantity <= 0 or self.unit_rate <= 0):
            raise UserError(_(
                "'%s' needs a Quantity and a Unit Rate greater than zero.", type_name))
        if self.show_persons and self.persons < 1:
            raise UserError(_("'%s' needs at least one person.", type_name))
        if self.show_period and not (self.period_from and self.period_to):
            raise UserError(_("'%s' needs both Period From and Period To.", type_name))
