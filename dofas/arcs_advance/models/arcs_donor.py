from odoo import _, fields, models
from odoo.exceptions import UserError

_ACC = "[('deprecated', '=', False), ('company_id', '=', company_id)]"


class ArcsDonor(models.Model):
    _inherit = "arcs.donor"

    advance_book = fields.Boolean(
        string="Book Advances to the Ledger",
        help="When ticked, issuing and liquidating advances of this donor's grants posts journal entries.")
    advance_journal_id = fields.Many2one(
        "account.journal", string="Advance Journal",
        domain="[('company_id', '=', company_id)]")
    advance_account_id = fields.Many2one(
        "account.account", string="Advance (Receivable) Account", domain=_ACC,
        help="Debited when an advance is locked; the holder becomes a debtor at that point.")
    advance_payable_account_id = fields.Many2one(
        "account.account", string="Advances Payable / Clearing Account", domain=_ACC,
        help="Liability credited when an advance is locked and debited when it is disbursed.")
    advance_cash_account_id = fields.Many2one(
        "account.account", string="Advance Cash/Bank Account", domain=_ACC,
        help="Credited when an advance is issued without choosing a bank journal.")
    advance_clearing_account_id = fields.Many2one(
        "account.account", string="Advance Clearing Account", domain=_ACC,
        help="Debited on liquidation to clear the advance receivable.")

    def _advance_accounting(self, *names):
        """Return the requested advance accounting records of this donor
        (names without the 'advance_' prefix and '_id' suffix), or raise a
        clear error naming the donor and what is missing."""
        self.ensure_one()
        labels = {
            "journal": "Advance Journal", "account": "Advance (Receivable) Account",
            "payable_account": "Advances Payable / Clearing Account",
            "cash_account": "Advance Cash/Bank Account",
            "clearing_account": "Advance Clearing Account"}
        values = [self["advance_%s_id" % n] for n in names]
        missing = [labels[n] for n, v in zip(names, values) if not v]
        if missing:
            raise UserError(_(
                "Donor '%(d)s' is missing: %(m)s. Set it on the donor, Accounting tab.",
                d=self.name, m=", ".join(missing)))
        return values[0] if len(values) == 1 else values
