from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ArcsAdvance(models.Model):
    _name = "arcs.advance"
    _description = "Cash Advance"
    _inherit = ["arcs.approval.mixin", "arcs.voucher.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        required=True,
        default=lambda s: _("New"),
        copy=False,
        readonly=True,
        help="Auto-generated reference number assigned when the advance is saved. "
             "Use this code to track and reference this advance in correspondence and reports.",
    )
    advance_type = fields.Selection(
        [("zone", "Region / Province"), ("employee", "Employee / Staff")],
        required=True,
        default="zone",
        tracking=True,
        help="Select the recipient type:\n"
             "• Region / Province – advance issued to a field office or provincial team.\n"
             "• Employee / Staff – advance issued directly to an individual staff member "
             "who becomes the accountable holder (debtor).",
    )
    zone_id = fields.Many2one(
        "arcs.zone",
        string="Region / Province",
        tracking=True,
        help="Select the zone or province that will receive and manage this advance. "
             "The zone manager is automatically suggested as the Holder.",
    )
    holder_user_id = fields.Many2one(
        "res.users",
        string="Holder (Debtor)",
        tracking=True,
        help="The person financially responsible for this advance. "
             "They are obligated to liquidate the full amount through justified expenses "
             "or return the unused cash. For an Employee/Staff advance this is normally "
             "derived automatically from Employee below (kept as its own field because "
             "record-rule and liquidation-ownership checks need a real login to compare "
             "against, which an hr.employee record doesn't guarantee).",
    )
    employee_id = fields.Many2one(
        "hr.employee", string="Employee", tracking=True,
        help="The staff member who holds and is accountable for this advance. "
             "Selecting an employee automatically fills in the Holder (their linked "
             "user, if any) and the debtor Partner below, and surfaces their "
             "Department and Position for reporting.",
    )
    department_id = fields.Many2one(
        related="employee_id.department_id", store=True, string="Department")
    job_id = fields.Many2one(
        related="employee_id.job_id", store=True, string="Position")
    employee_code = fields.Char(
        related="employee_id.employee_code", string="Employee Code", readonly=True,
        help="The selected employee's unique ARCS identifier - confirms exactly which "
             "person this advance is for when several employees share the same name.")
    # ── NEW: Partner field for charging / accounting purposes ──────────────────
    partner_id = fields.Many2one(
        "res.partner",
        string="Advance To (Partner)",
        tracking=True,
        help="The partner record linked to this advance for accounting and charging purposes. "
             "For employee advances, this is typically the employee's related partner. "
             "Select the individual or entity that will be debited in the payable/receivable ledger.",
    )
    grant_id = fields.Many2one(
        "arcs.grant",
        string="Grant",
        tracking=True,
        help="The donor grant funding this advance. "
             "Selecting a grant filters the available budget lines to only those belonging to it.",
    )
    budget_line_id = fields.Many2one(
        "arcs.budget.line",
        string="Budget Line",
        domain="[('grant_id','=',grant_id), ('budget_state','=','approved')]",
        help="The specific budget line within the selected grant that will absorb this advance. "
             "Only budget lines on an Approved budget version, belonging to the selected grant, "
             "are shown.",
    )
    project_id = fields.Many2one(
        "arcs.project", string="Project", domain="[('grant_id', '=', grant_id)]",
        help="Optional: the project this advance is funding. Purely a tag for traceability "
             "and reporting - it does not reserve anything against the project's own ceiling; "
             "the actual budget consumption still happens when the expenses justifying this "
             "advance are recorded.")
    activity_id = fields.Many2one(
        "arcs.activity", string="Activity", domain="[('project_id', '=', project_id)]",
        help="Optional: the specific activity this advance is funding, for the same "
             "traceability purpose as Project above.")
    company_id = fields.Many2one(
        "res.company",
        default=lambda s: s.env.company,
        help="Company issuing this advance.",
    )
    currency_id = fields.Many2one(
        "res.currency",
        default=lambda s: s.env.company.currency_id,
        help="Currency in which the advance is disbursed. "
             "The system will convert to the company's base currency when posting journal entries.",
    )
    amount = fields.Monetary(
        string="Amount Sent",
        currency_field="currency_id",
        tracking=True,
        help="Total cash amount disbursed to the holder. "
             "Must be greater than zero before the advance can be issued.",
    )
    date = fields.Date(
        default=fields.Date.context_today,
        tracking=True,
        help="Date the advance was (or will be) disbursed. "
             "This date is used for currency conversion and journal entry posting.",
    )
    reference = fields.Char(
        help="External reference such as a payment voucher number, cheque number, or "
             "bank transfer reference. Used for reconciliation and audit trail purposes.",
    )
    disbursement_journal_id = fields.Many2one(
        "account.journal",
        string="Bank/Cash Journal",
        domain="[('type', 'in', ('bank', 'cash'))]",
        tracking=True,
        help="The bank or cash journal this advance is intended to be paid out through. "
             "Shown on the printed Advance Summary so the reviewer/signer can see exactly "
             "which account the money will leave from, and pre-selected (but still "
             "changeable) when you actually issue the advance through the Disbursement "
             "wizard - so what was printed and signed is what actually gets posted unless "
             "someone deliberately changes it there.",
    )
    bank_withdrawal_date = fields.Date(
        string="Bank Withdrawal Date", readonly=True, copy=False, tracking=True,
        help="The date the cash was actually withdrawn from the bank for this advance. "
             "Entered in the Disburse Advance wizard and logged in the chatter, so it can "
             "be matched against the bank statement during reconciliation.")
    disbursement_account_id = fields.Many2one(
        related="disbursement_journal_id.default_account_id",
        string="Disbursement Account", readonly=True,
        help="The journal's own default account - the account the cash will actually be "
             "credited from once issued.",
    )
    note = fields.Text(
        help="Free-text remarks about this advance — e.g. purpose, conditions, or instructions "
             "for the holder regarding liquidation deadlines.",
    )
    state = fields.Selection(
        [("draft", "Draft"), ("locked", "Locked"), ("issued", "Issued"),
         ("closed", "Closed"), ("cancelled", "Cancelled")],
        default="draft",
        required=True,
        tracking=True,
        copy=False,
        help="Lifecycle of the advance:\n"
             "• Draft – being prepared, not yet committed.\n"
             "• Locked – amount committed and the holder already debited via a real "
             "accrual journal entry, but cash hasn't moved yet; the required step "
             "before disbursement.\n"
             "• Issued – cash has actually been sent to the holder; liquidation can begin.\n"
             "• Closed – fully liquidated or all outstanding cash returned.\n"
             "• Cancelled – voided before disbursement (no liquidations allowed).",
    )
    lock_move_id = fields.Many2one(
        "account.move",
        string="Lock (Accrual) Entry",
        readonly=True,
        copy=False,
        help="Journal entry posted when the advance is locked: debits the Advance "
             "(Receivable) Account - the holder is now formally debited - and credits "
             "the Advances Payable / Clearing Account, representing cash the "
             "organisation is committed to paying out but hasn't yet. Always posted, "
             "regardless of the 'Book Advances to the Ledger' toggle - locking is a "
             "real accrual event, not an optional bookkeeping preference.",
    )
    move_id = fields.Many2one(
        "account.move",
        string="Disbursement Entry",
        readonly=True,
        copy=False,
        help="Journal entry posted when the advance is actually disbursed: clears the "
             "Advances Payable / Clearing Account booked at locking and credits Cash "
             "(if ledger booking is enabled in settings, for the legacy direct-issue "
             "path - always posted when going through the Disbursement wizard).",
    )
    settlement_move_ids = fields.Many2many(
        "account.move", "arcs_advance_settlement_move_rel", "advance_id", "move_id",
        string="Settlement Entries", readonly=True, copy=False,
        help="Every journal entry posted by Settle Advance against this advance - a cash "
             "return or a reimbursement can happen more than once (partial settlements), "
             "so this can hold several entries over the advance's life.",
    )
    settlement_move_count = fields.Integer(compute="_compute_settlement_move_count")
    liquidation_ids = fields.One2many(
        "arcs.advance.liquidation",
        "advance_id",
        string="Liquidations",
        help="Liquidation records submitted by the holder to justify expenses against this advance.",
    )
    liquidation_count = fields.Integer(compute="_compute_liquidation_count")
    expense_ids = fields.Many2many(
        "arcs.expense", compute="_compute_expense_ids", string="Justified Expenses",
        help="Every posted expense justified against this advance, across all of its "
             "liquidations - the same expenses, in one place, whichever liquidation they "
             "were reported on.",
    )
    expense_count = fields.Integer(compute="_compute_expense_ids")
    reported_amount = fields.Monetary(
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
        help="Sum of all approved or posted liquidation amounts. "
             "Represents expenses already justified and accepted.",
    )
    returned_amount = fields.Monetary(
        string="Cash Returned",
        currency_field="currency_id",
        tracking=True,
        help="Amount of unspent cash physically returned by the holder to HQ. "
             "Enter this directly, or use the Settle Advance action to record it "
             "together with a real journal entry and a mandatory receipt/slip.",
    )
    reimbursed_amount = fields.Monetary(
        string="Cash Reimbursed to Holder",
        currency_field="currency_id",
        tracking=True,
        help="Amount paid back to the holder because they spent more than this "
             "advance and covered the difference themselves. Only meaningful when "
             "Allow Liquidation Above Advance is enabled below. Set via the "
             "Settle Advance action together with a real journal entry and a "
             "mandatory payment slip.",
    )
    allow_over_liquidation = fields.Boolean(
        string="Allow Liquidation Above Advance", default=False, tracking=True,
        help="Off by default, matching the normal rule that a holder cannot justify "
             "more than what they were given. Switch on for the (unusual but valid) "
             "case where the holder may legitimately spend more than the advance and "
             "front the difference themselves - e.g. an acquisition whose confirmed "
             "price can end up a little higher than the advance issued for it - which "
             "is then paid back to them via Settle Advance instead of being blocked.",
    )
    outstanding_amount = fields.Monetary(
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
        help="Amount still to be accounted for: Amount Sent + Reimbursed − Reported − "
             "Returned. Positive means the holder still holds cash or hasn't justified "
             "everything; negative means the holder is owed a reimbursement for having "
             "spent more than the advance (only possible when Allow Liquidation Above "
             "Advance is on). Must reach exactly zero before the advance can be closed.",
    )
    cash_balance = fields.Monetary(
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
        help="Remaining cash in the holder's hands: Amount Sent + Reimbursed − Reported "
             "− Returned. Equivalent to Outstanding Amount; positive means the holder "
             "still holds cash, negative means they are owed a reimbursement.",
    )

    # ── Compute ───────────────────────────────────────────────────────────────

    @api.depends("amount", "returned_amount", "reimbursed_amount",
                "liquidation_ids.amount", "liquidation_ids.state")
    def _compute_amounts(self):
        for a in self:
            reported = sum(
                a.liquidation_ids.filtered(
                    lambda l: l.state in ("approved", "posted")
                ).mapped("amount")
            )
            a.reported_amount = reported
            balance = a.amount + a.reimbursed_amount - reported - a.returned_amount
            a.outstanding_amount = balance
            a.cash_balance = balance

    # ── Onchange helpers ──────────────────────────────────────────────────────

    @api.onchange("zone_id")
    def _onchange_zone(self):
        """Auto-populate Holder from zone manager; auto-fill partner from user."""
        if self.zone_id and self.zone_id.manager_id and not self.holder_user_id:
            self.holder_user_id = self.zone_id.manager_id
        if self.holder_user_id and not self.partner_id:
            self.partner_id = self.holder_user_id.partner_id

    @api.onchange("employee_id")
    def _onchange_employee(self):
        """Derive the Holder (login) and debtor Partner from the selected
        employee. Both stay editable afterwards in case the employee has no
        linked user or a different partner should be charged.

        Not every employee has an Odoo login (`user_id`) - many field staff
        never will - so the debtor Partner can't always come from there.
        Falls back to the employee's own Work Contact / Home Address
        partner in that case, via _derive_employee_partner(), so locking an
        employee advance doesn't dead-end with 'set the partner first' for
        the (common) case of an employee with no login."""
        if self.employee_id:
            if self.employee_id.user_id:
                self.holder_user_id = self.employee_id.user_id
            partner = self._derive_employee_partner(self.employee_id)
            if partner:
                self.partner_id = partner
            outstanding = self._outstanding_advances_for_employee(self.employee_id)
            if outstanding:
                lines = "\n".join(
                    "• %s: %.2f %s still outstanding" % (
                        a.name, a.outstanding_amount, a.currency_id.name or "")
                    for a in outstanding)
                return {"warning": {
                    "title": _("This employee already has an unsettled advance"),
                    "message": _(
                        "%(emp)s already has %(count)d issued advance(s) not yet "
                        "fully settled:\n\n%(lines)s\n\n"
                        "You can still continue if this additional advance is "
                        "legitimate - just make sure it's intended."
                    ) % {"emp": self.employee_id.name, "count": len(outstanding), "lines": lines},
                }}

    def _outstanding_advances_for_employee(self, employee):
        """Every other Issued advance for this employee that still has a
        non-zero Outstanding balance (i.e. not yet fully liquidated/settled).
        Used both for the onchange pop-up (data-entry time) and the Lock-time
        chatter note (belt-and-suspenders for advances created without going
        through the form, e.g. from an approved Acquisition request)."""
        others = self.search([
            ("employee_id", "=", employee.id),
            ("state", "=", "issued"),
            ("id", "!=", self._origin.id if self._origin else False),
        ])
        return others.filtered(
            lambda a: a.currency_id.compare_amounts(a.outstanding_amount, 0.0) != 0)

    def _derive_employee_partner(self, employee):
        """Best-effort debtor Partner for an employee advance. Prefers the
        employee's linked login (res.users.partner_id, also the Holder),
        then falls back - in order - to whichever of the employee's own
        contact fields actually exists on this database (hr.employee's
        'Work Contact' and/or 'Home Address' partner fields have varied by
        Odoo version), so an employee with no Odoo login at all still gets
        a real partner for the accounting entry to reconcile against,
        instead of silently staying blank until someone hits the error at
        Lock time with no way to fix it from there."""
        if not employee:
            return self.env["res.partner"]
        if employee.user_id and employee.user_id.partner_id:
            return employee.user_id.partner_id
        for field_name in ("work_contact_id", "address_home_id"):
            if field_name in employee._fields:
                partner = employee[field_name]
                if partner:
                    return partner
        return self.env["res.partner"]

    @api.onchange("holder_user_id")
    def _onchange_holder_user(self):
        """Auto-fill partner from the selected user's linked partner record."""
        if self.holder_user_id and not self.partner_id:
            self.partner_id = self.holder_user_id.partner_id

    @api.onchange("advance_type")
    def _onchange_advance_type(self):
        """Clear type-specific fields when switching advance type."""
        if self.advance_type == "zone":
            self.holder_user_id = False
            self.employee_id = False
        elif self.advance_type == "employee":
            self.zone_id = False

    # ── Constraints ───────────────────────────────────────────────────────────

    @api.constrains("advance_type", "zone_id", "employee_id")
    def _check_holder(self):
        for a in self:
            if a.advance_type == "zone" and not a.zone_id:
                raise ValidationError(_("Please select a Region / Province for a zone advance."))
            if a.advance_type == "employee" and not a.employee_id:
                raise ValidationError(_("Please select the Employee for an employee advance."))

    @api.constrains("amount")
    def _check_amount_positive(self):
        for a in self:
            if a.amount < 0:
                raise ValidationError(_("The advance amount cannot be negative."))

    @api.constrains("returned_amount", "reimbursed_amount")
    def _check_returned_amount(self):
        for a in self:
            if a.returned_amount < 0:
                raise ValidationError(_("The returned cash amount cannot be negative."))
            if a.reimbursed_amount < 0:
                raise ValidationError(_("The reimbursed cash amount cannot be negative."))
            if a.returned_amount > a.amount:
                raise ValidationError(_(
                    "Returned cash (%(ret)s) cannot exceed the total Amount Sent (%(sent)s)."
                ) % {"ret": a.returned_amount, "sent": a.amount})

    @api.constrains("date")
    def _check_date(self):
        for a in self:
            if not a.date:
                raise ValidationError(_("The advance date is required."))

    # ── Sequence ──────────────────────────────────────────────────────────────

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("arcs.advance") or _("New")
                )
            # Auto-fill holder/partner from employee if not provided
            if vals.get("employee_id") and not vals.get("holder_user_id"):
                employee = self.env["hr.employee"].browse(vals["employee_id"])
                if employee.user_id:
                    vals["holder_user_id"] = employee.user_id.id
            # Auto-fill partner from user if not provided
            if vals.get("holder_user_id") and not vals.get("partner_id"):
                user = self.env["res.users"].browse(vals["holder_user_id"])
                if user.partner_id:
                    vals["partner_id"] = user.partner_id.id
            # Still nothing? Fall back to the employee's own contact record
            # (Work Contact / Home Address) - covers the common case of an
            # employee with no Odoo login at all, e.g. most acquisitions'
            # 'Requested By' won't have a user account. Without this, any
            # caller creating an advance programmatically (like
            # arcs_request.action_disburse_advance) silently leaves
            # partner_id blank and Lock later fails with no context.
            if vals.get("employee_id") and not vals.get("partner_id"):
                employee = self.env["hr.employee"].browse(vals["employee_id"])
                partner = self._derive_employee_partner(employee)
                if partner:
                    vals["partner_id"] = partner.id
        return super().create(vals_list)

    # ── State transitions ─────────────────────────────────────────────────────

    def action_lock(self):
        """Lock the advance and debit the holder BEFORE any cash actually
        moves - the accrual half of proper double-entry accounting for a
        cash advance, mirroring the Commit & Reserve -> Expense pattern
        arcs_request already uses for acquisitions (reserve the budget line
        first, post the real expense against it later).

        Posts Dr Advance (Receivable) Account / Cr Advances Payable /
        Clearing Account: the holder is now formally debited and the
        amount committed, while the offsetting credit sits in a liability
        account representing cash the organisation is committed to paying
        out but hasn't yet - cleared only once the advance is actually
        disbursed (action_issue). Always posts a real entry, regardless of
        the 'Book Advances to the Ledger' toggle - which only ever governed
        the older direct-issue path's bookkeeping choice, not this new,
        mandatory accrual step."""
        for a in self:
            if a.state != "draft":
                raise UserError(_("Only draft advances can be locked."))
            if not a.amount or a.amount <= 0:
                raise UserError(_("The advance amount must be greater than zero before locking."))
            if a.advance_type == "employee" and not a.partner_id:
                raise UserError(_(
                    "Please set the Advance To (Partner) before locking an employee advance."
                ))
            if a.advance_type == "employee" and a.employee_id:
                outstanding = a._outstanding_advances_for_employee(a.employee_id)
                if outstanding:
                    a.message_post(body=_(
                        "Note: %(emp)s already had %(count)d unsettled issued advance(s) "
                        "totalling %(total).2f %(cur)s outstanding when this advance was "
                        "locked."
                    ) % {
                        "emp": a.employee_id.name, "count": len(outstanding),
                        "total": sum(outstanding.mapped("outstanding_amount")),
                        "cur": a.currency_id.name or "",
                    })
            a.lock_move_id = a._create_lock_move().id
        return self._transition("locked", "lock")

    def action_issue(self, journal_id=False):
        """Physically disburse an already-LOCKED advance. Locking first is
        mandatory - see action_lock() - so the holder is always debited via
        a real accrual entry before any cash moves; this method only ever
        clears that already-booked liability, it never touches the Advance
        (Receivable) Account itself again.

        Two distinct paths for the disbursement leg specifically, by
        design:

        - Called with no `journal_id` (the original signature, used by any
          existing direct caller): posts the disbursement entry only if the
          company's 'Book Advances to the Ledger' toggle is on, through the
          company's fixed default journal/cash account - zero behavior
          change, for that leg only, from any advance not going through the
          new Disbursement wizard.
        - Called with an explicit `journal_id` (the Disbursement wizard, on
          arcs.advance directly or via an acquisition's 'Disburse
          Advance'): ALWAYS posts, through the caller's chosen bank/cash
          journal, using that journal's own default account for the cash
          leg - a real amount is physically leaving that account, so it
          needs a real, reconciliation-ready entry regardless of the
          ledger-booking toggle. Same principle already applied to Settle
          Advance."""
        for a in self:
            if a.state != "locked":
                raise UserError(_(
                    "Only locked advances can be disbursed. Lock the advance first - "
                    "this debits the holder and commits the amount before any cash "
                    "moves."))
            if journal_id:
                a.move_id = a._create_issue_move(journal_id=journal_id).id
            elif a.company_id.arcs_advance_book:
                a.move_id = a._create_issue_move().id
        return self._transition("issued", "issue")

    def action_close(self):
        for a in self:
            if a.state != "issued":
                raise UserError(_("Only issued advances can be closed."))
            if a.currency_id.compare_amounts(a.outstanding_amount, 0.0) != 0:
                if a.outstanding_amount > 0:
                    raise UserError(_(
                        "Advance '%(name)s' still has %(amount).2f %(currency)s outstanding. "
                        "Please liquidate all expenses or record the returned cash first."
                    ) % {
                        "name": a.name,
                        "amount": a.outstanding_amount,
                        "currency": a.currency_id.name or "",
                    })
                else:
                    raise UserError(_(
                        "Advance '%(name)s' still owes the holder %(amount).2f %(currency)s "
                        "in reimbursement. Use Settle Advance to pay it back first."
                    ) % {
                        "name": a.name,
                        "amount": -a.outstanding_amount,
                        "currency": a.currency_id.name or "",
                    })
        return self._transition("closed", "close")

    def action_cancel(self, reason=False):
        for a in self:
            if a.state == "issued" and a.liquidation_ids:
                raise UserError(_(
                    "Cannot cancel advance '%(name)s' because it already has liquidation records. "
                    "Cancel or delete the liquidations first."
                ) % {"name": a.name})
            if a.state == "locked" and a.lock_move_id:
                # The holder was already debited at lock time - reverse that
                # accrual so cancelling a locked (never actually disbursed)
                # advance doesn't leave a dangling receivable/payable pair
                # sitting in the books forever.
                a._reverse_move(a.lock_move_id, _("Advance cancelled: %s") % a.name)
        return self._transition("cancelled", "cancel", comment=reason)

    def _reverse_move(self, move, ref):
        """Post a standard Odoo reversal of `move` (same mechanism used
        throughout Accounting for undoing a posted entry) rather than
        unlinking it - a posted move is part of the permanent audit trail
        and must stay visible, reversed rather than erased."""
        self.ensure_one()
        if not move or move.state != "posted":
            return self.env["account.move"]
        reversal = move._reverse_moves(default_values_list=[{
            "date": fields.Date.context_today(self), "ref": ref,
        }])
        reversal.action_post()
        return reversal

    # ── Journal entry helpers ─────────────────────────────────────────────────

    def _company_amount(self, amount):
        self.ensure_one()
        c = self.company_id
        if self.currency_id and c.currency_id and self.currency_id != c.currency_id:
            return self.currency_id._convert(
                amount, c.currency_id, c, self.date or fields.Date.context_today(self)
            )
        return amount

    def _advance_analytic_distribution(self):
        """Best-effort analytic tag from the selected Budget Line's own
        analytic account, exactly like arcs.expense already does - so an
        advance's Lock/Issue/Settlement entries show up correctly against
        the same grant/budget-line in analytic (by-fund) reporting. Empty
        when no Budget Line is set - Budget Line is optional on an advance,
        unlike on arcs.expense, so this is never enforced as a requirement."""
        self.ensure_one()
        analytic = self.budget_line_id.analytic_account_id
        return {str(analytic.id): 100} if analytic else {}

    def _create_lock_move(self):
        """The accrual leg, posted by action_lock(): Dr Advance (Receivable)
        Account / Cr Advances Payable / Clearing Account. Always uses the
        company's own Advance Journal (a miscellaneous/accrual journal - no
        real cash journal is involved yet, nothing has been paid out)."""
        self.ensure_one()
        c = self.company_id
        adv = c.arcs_advance_account_id
        payable = c.arcs_advance_payable_account_id
        journal = c.arcs_advance_journal_id
        if not adv or not payable or not journal:
            raise UserError(_(
                "Please configure the Advance Journal, the Advance (Receivable) "
                "Account, and the Advances Payable / Clearing Account under "
                "Settings → ARCS Configuration before locking advances."
            ))
        amount = self._company_amount(self.amount)
        ref = _("Advance locked (accrual): %s") % self.name
        analytic = self._advance_analytic_distribution()
        move_vals = {
            "move_type": "entry",
            "journal_id": journal.id,
            "date": self.date,
            "ref": ref,
            "company_id": c.id,
            "line_ids": [
                (0, 0, {
                    "name": ref,
                    "account_id": adv.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "debit": amount,
                    "credit": 0.0,
                    "analytic_distribution": analytic,
                }),
                (0, 0, {
                    "name": ref,
                    "account_id": payable.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "debit": 0.0,
                    "credit": amount,
                    "analytic_distribution": analytic,
                }),
            ],
        }
        move = self.env["account.move"].sudo().create(move_vals)
        move.action_post()
        return move

    def _create_issue_move(self, journal_id=False):
        """The actual-disbursement leg, posted by action_issue(): Dr
        Advances Payable / Clearing Account (clearing the liability booked
        at lock time - never the Advance Receivable account again, that
        was already debited by _create_lock_move) / Cr Cash. Combined with
        the lock move, the net effect across both entries is exactly
        Dr Advance (Receivable) / Cr Cash - identical to the pre-locking
        single-entry design, just split into two audit-trail-visible,
        separately-timestamped moves."""
        self.ensure_one()
        c = self.company_id
        payable = c.arcs_advance_payable_account_id
        if not payable:
            raise UserError(_(
                "Please configure the Advances Payable / Clearing Account under "
                "Settings → ARCS Configuration before disbursing advances."
            ))
        if journal_id:
            # Explicit real disbursement: use the chosen journal's own
            # default account for the cash leg, so this entry actually
            # reconciles against that journal's bank statement - matching
            # exactly how Settle Advance's journal entries are built.
            journal = self.env["account.journal"].browse(journal_id)
            cash = journal.default_account_id
            if not cash:
                raise UserError(_(
                    "The journal '%s' has no default account set.") % journal.name)
        else:
            journal = c.arcs_advance_journal_id
            cash = c.arcs_advance_cash_account_id
            if not journal or not cash:
                raise UserError(_(
                    "Please configure the Advance Journal and Advance Cash/Bank Account "
                    "under Settings → ARCS Configuration before issuing advances."
                ))
        amount = self._company_amount(self.amount)
        ref = _("Advance disbursed: %s") % self.name
        analytic = self._advance_analytic_distribution()
        move_vals = {
            "move_type": "entry",
            "journal_id": journal.id,
            "date": self.date,
            "ref": ref,
            "company_id": c.id,
            "line_ids": [
                (0, 0, {
                    "name": ref,
                    "account_id": payable.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "debit": amount,
                    "credit": 0.0,
                    "analytic_distribution": analytic,
                }),
                (0, 0, {
                    "name": ref,
                    "account_id": cash.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "debit": 0.0,
                    "credit": amount,
                    "analytic_distribution": analytic,
                }),
            ],
        }
        move = self.env["account.move"].sudo().create(move_vals)
        move.action_post()
        return move

    def action_view_move(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    def action_view_lock_move(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.lock_move_id.id,
            "view_mode": "form",
        }

    # ---------------- voucher printing ----------------
    def _voucher_title(self):
        return _("Cash Advance Summary")

    def _voucher_subtitle(self):
        return _("For review, signature, and issuance")

    def _voucher_party_label(self):
        return _("Employee") if self.advance_type == "employee" else _("Region / Province")

    def _voucher_party_name(self):
        self.ensure_one()
        if self.advance_type == "employee":
            parts = [self.employee_id.name]
            if self.employee_code:
                parts.append("(%s)" % self.employee_code)
            if self.job_id:
                parts.append("- %s" % self.job_id.name)
            if self.department_id:
                parts.append("- %s" % self.department_id.name)
            return " ".join(p for p in parts if p)
        return self.zone_id.name or ""

    def _voucher_context_line(self):
        self.ensure_one()
        parts = []
        if self.note:
            parts.append(_("Purpose: %s") % self.note)
        funding = " / ".join(p for p in (self.grant_id.name, self.budget_line_id.name) if p)
        if funding:
            parts.append(_("Funding: %s") % funding)
        return " | ".join(parts) if parts else False

    def _voucher_show_context_line(self):
        # Funding and purpose are printed through the details grid and the
        # note box instead (see below), so the one-line summary is skipped.
        return False

    def _voucher_note(self):
        self.ensure_one()
        return self.note or False

    def _voucher_extra_details(self):
        """Details grid printed on the Advance Summary: the same information
        as the advance form, in the same reading order. Empty values are
        left out so the print stays compact."""
        self.ensure_one()
        cur = self.currency_id.name or ""

        def money(value):
            return "%.2f %s" % (value, cur)

        type_label = dict(self._fields["advance_type"].selection).get(self.advance_type)
        state_label = dict(self._fields["state"].selection).get(self.state)
        pairs = [
            (_("Advance Type"), type_label),
            (_("Holder (Debtor)"), self.holder_user_id.name),
            (_("Advance To (Partner)"), self.partner_id.name),
            (_("Date"), self.date and str(self.date)),
            (_("Reference"), self.reference),
            (_("Grant"), self.grant_id.display_name),
            (_("Budget Line"), self.budget_line_id.display_name),
            (_("Project"), self.project_id.display_name),
            (_("Activity"), self.activity_id.display_name),
            (_("Amount Sent"), money(self.amount)),
            (_("Bank/Cash Journal"), self.disbursement_journal_id.name),
            (_("Disbursement Account"), self.disbursement_account_id.display_name),
            (_("Bank Withdrawal Date"), self.bank_withdrawal_date and str(self.bank_withdrawal_date)),
            (_("Status"), state_label),
        ]
        if self.state in ("issued", "closed"):
            pairs += [
                (_("Reported"), money(self.reported_amount)),
                (_("Returned"), money(self.returned_amount)),
                (_("Outstanding"), money(self.outstanding_amount)),
            ]
        return [(label, value) for label, value in pairs if value]

    def _voucher_lines(self):
        """Once actually disbursed (move_id posted), fall back to the real
        entry - the mixin default already does exactly that. Before that -
        still Locked, printed for physical review/signature ahead of
        issuing - there is no disbursement entry yet, so this previews
        precisely the entry Issue Advance is about to post: Dr the
        Advances Payable/Clearing Account (clearing the liability booked
        at Lock) / Cr the intended Bank/Cash journal's own account. This
        is what lets the signer see exactly which account the cash will
        leave from before it actually happens."""
        self.ensure_one()
        if self.move_id:
            return super()._voucher_lines()
        payable = self.company_id.arcs_advance_payable_account_id
        cash = self.disbursement_account_id or self.company_id.arcs_advance_cash_account_id
        journal = self.disbursement_journal_id or self.company_id.arcs_advance_journal_id
        return [
            {"account": payable.display_name if payable else _("Advances Payable / Clearing - not configured"),
             "description": _("Advance to %(who)s: %(name)s") % {
                 "who": self._voucher_party_name(), "name": self.name},
             "debit": self.amount, "credit": 0.0},
            {"account": cash.display_name if cash else _("Select a Bank/Cash Journal above"),
             "description": journal.name if journal else _("Journal not yet selected"),
             "debit": 0.0, "credit": self.amount},
        ]

    def action_print_voucher(self):
        self.ensure_one()
        return self.env.ref("arcs_advance.action_report_advance_summary").report_action(self)

    def _compute_liquidation_count(self):
        for a in self:
            a.liquidation_count = len(a.liquidation_ids)

    @api.depends("liquidation_ids.expense_ids")
    def _compute_expense_ids(self):
        for a in self:
            expenses = a.liquidation_ids.mapped("expense_ids")
            a.expense_ids = [(6, 0, expenses.ids)]
            a.expense_count = len(expenses)

    @api.depends("settlement_move_ids")
    def _compute_settlement_move_count(self):
        for a in self:
            a.settlement_move_count = len(a.settlement_move_ids)

    def action_view_expenses(self):
        """Smart-button target: every posted expense justified against this
        advance, across all its liquidations - each still opens to its own
        Journal Entry via its own 'View Move' action from there, so the
        expense and its own posting stay one click apart, same as always."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Justified Expenses"),
            "res_model": "arcs.expense",
            "view_mode": "tree,form",
            "domain": [("id", "in", self.expense_ids.ids)],
        }

    def action_view_settlement_moves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Settlement Entries"),
            "res_model": "account.move",
            "view_mode": "tree,form",
            "domain": [("id", "in", self.settlement_move_ids.ids)],
        }

    def action_create_liquidation(self):
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Only issued advances can be liquidated."))
        return {
            "type": "ir.actions.act_window",
            "name": _("New Liquidation"),
            "res_model": "arcs.advance.liquidation",
            "view_mode": "form",
            "target": "current",
            "context": {"default_advance_id": self.id},
        }

    def action_open_disbursement_wizard(self):
        self.ensure_one()
        if self.state != "locked":
            raise UserError(_(
                "Only locked advances can be disbursed. Use 'Lock Advance' first - "
                "this debits the holder and commits the amount before any cash moves."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Disburse Advance"),
            "res_model": "arcs.advance.disbursement.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_advance_id": self.id},
        }

    def action_open_settlement_wizard(self):
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Only issued advances can be settled."))
        if self.currency_id.compare_amounts(self.outstanding_amount, 0.0) == 0:
            raise UserError(_(
                "There is nothing to settle - Outstanding is already zero. "
                "You can Close this advance directly."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Settle Advance"),
            "res_model": "arcs.advance.settlement.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_advance_id": self.id},
        }

    def action_view_liquidations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Liquidations"),
            "res_model": "arcs.advance.liquidation",
            "view_mode": "tree,form",
            "domain": [("advance_id", "=", self.id)],
            "context": {"default_advance_id": self.id},
        }
