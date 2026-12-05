from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsDonorAccounting(TransactionCase):
    """Journals and accounts belong to each donor, never to the company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.acc = cls.env["account.account"].create(
            {"name": "Donor Src DA", "code": "ARCSDA100", "account_type": "asset_cash"})
        cls.bank_a = cls.env["account.journal"].create(
            {"name": "Bank A DA", "type": "bank", "code": "DABA", "company_id": company.id})
        cls.bank_b = cls.env["account.journal"].create(
            {"name": "Bank B DA", "type": "bank", "code": "DABB", "company_id": company.id})
        cls.donor_a = cls.env["arcs.donor"].create({
            "name": "Donor A DA", "code": "DAA", "donor_type": "multilateral",
            "bank_journal_ids": [(6, 0, cls.bank_a.ids)], "receipt_account_id": cls.acc.id})
        cls.donor_b = cls.env["arcs.donor"].create({
            "name": "Donor B DA", "code": "DAB", "donor_type": "multilateral",
            "bank_journal_ids": [(6, 0, cls.bank_b.ids)]})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "G", "donor_id": cls.donor_a.id, "agreement_number": "AG-DA",
            "currency_id": company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})

    def _receipt(self, **extra):
        vals = {"grant_id": self.grant.id, "amount": 100.0, "received_date": "2026-02-01"}
        vals.update(extra)
        return self.env["arcs.fund.receipt"].create(vals)

    def test_receipt_picks_the_donors_journal_and_account(self):
        receipt = self._receipt()
        self.assertEqual(receipt.journal_id, self.bank_a)
        self.assertEqual(receipt.receivable_account_id, self.acc)

    def test_receipt_cannot_use_another_donors_journal(self):
        with self.assertRaises(ValidationError):
            self._receipt(journal_id=self.bank_b.id)

    def test_missing_expense_accounting_names_the_donor(self):
        with self.assertRaises(UserError) as err:
            self.donor_a._expense_accounting()
        self.assertIn("Donor A DA", err.exception.args[0])
