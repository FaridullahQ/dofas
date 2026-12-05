from odoo import _, fields, models
from odoo.exceptions import UserError


class ArcsDonor(models.Model):
    _inherit = "arcs.donor"

    expense_journal_id = fields.Many2one(
        "account.journal", string="Expense Journal",
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]",
        help="Journal used to book the expense entries of this donor's grants.")
    expense_clearing_account_id = fields.Many2one(
        "account.account", string="Expense Clearing Account",
        domain="[('deprecated', '=', False), ('company_id', '=', company_id)]",
        help="Counterpart account credited when an expense of this donor's grants is posted.")

    def _expense_accounting(self):
        """(journal, clearing account) of this donor, or a clear error."""
        self.ensure_one()
        if not self.expense_journal_id or not self.expense_clearing_account_id:
            raise UserError(_(
                "Donor '%s' has no Expense Journal / Expense Clearing Account. "
                "Set them on the donor, Accounting tab.") % self.name)
        return self.expense_journal_id, self.expense_clearing_account_id
