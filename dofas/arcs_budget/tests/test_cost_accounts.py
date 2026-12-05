from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsDonorCostAccounts(TransactionCase):
    """A budget line takes its cost accounts from the donor's own list."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Acc = cls.env["account.account"]
        cls.own = Acc.create({"name": "Own cost", "code": "ARCSCA01", "account_type": "expense"})
        cls.other = Acc.create({"name": "Other cost", "code": "ARCSCA02", "account_type": "expense"})
        cls.donor = cls.env["arcs.donor"].create({"name": "Cost Donor", "donor_type": "ingo"})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "G", "donor_id": cls.donor.id, "agreement_number": "AG-CA",
            "currency_id": cls.env.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})
        cls.budget = cls.env["arcs.budget"].create({"grant_id": cls.grant.id})

    def _line(self, accounts):
        return self.env["arcs.budget.line"].create({
            "budget_id": self.budget.id, "name": "L", "planned_amount": 100.0,
            "account_ids": [(6, 0, accounts.ids)]})

    def test_donor_without_list_is_not_blocked_by_the_check(self):
        # the screen offers nothing until the list exists; the server-side check starts with the list
        self.assertTrue(self._line(self.other))

    def test_only_donor_accounts_accepted(self):
        self.donor.cost_account_ids = self.own
        self.assertTrue(self._line(self.own))
        with self.assertRaises(ValidationError):
            self._line(self.other)
        line = self._line(self.own)
        with self.assertRaises(ValidationError):
            line.account_ids = self.own | self.other

    def test_budget_exposes_the_donor_list_for_the_screen(self):
        self.donor.cost_account_ids = self.own
        self.assertEqual(self.budget.donor_cost_account_ids, self.own)
