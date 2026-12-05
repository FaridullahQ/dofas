from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsCashGuard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.plan = cls.env["account.analytic.plan"].create({"name": "ARCS Grants"})
        cls.company.arcs_default_analytic_plan_id = cls.plan
        cls.exp_acc = cls.env["account.account"].create(
            {"name": "Programme", "code": "ARCS600", "account_type": "expense"})
        cls.clearing = cls.env["account.account"].create(
            {"name": "Clearing", "code": "ARCS200", "account_type": "liability_current"})
        cls.journal = cls.env["account.journal"].create(
            {"name": "ARCS", "type": "general", "code": "ARCSX", "company_id": cls.company.id})

        cls.donor = cls.env["arcs.donor"].create(
            {"name": "UNDP", "code": "UNDP", "donor_type": "multilateral"})
        cls.donor.write({"expense_journal_id": cls.journal.id, "expense_clearing_account_id": cls.clearing.id})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "Health", "grant_number": "GR-1", "donor_id": cls.donor.id,
            "currency_id": cls.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})
        cls.budget = cls.env["arcs.budget"].create({"grant_id": cls.grant.id})
        cls.line = cls.env["arcs.budget.line"].create({
            "budget_id": cls.budget.id, "name": "Salaries",
            "account_ids": [(6, 0, cls.exp_acc.ids)], "planned_amount": 1000.0})
        cls.budget.action_approve()
        cls.grant.action_submit()
        cls.grant.action_approve()
        cls.grant.action_activate()

    def _exp(self, amount):
        return self.env["arcs.expense"].create({
            "grant_id": self.grant.id, "budget_line_id": self.line.id,
            "account_id": self.exp_acc.id, "amount": amount, "date": "2026-06-01"})

    def _received(self, amount):
        """A posted receipt (state forced: the voucher/attachment rules are not under test)."""
        bank = self.env["account.journal"].create(
            {"name": "Bank CG", "type": "bank", "code": "CGBNK", "company_id": self.company.id})
        r = self.env["arcs.fund.receipt"].create({
            "grant_id": self.grant.id, "amount": amount, "received_date": "2026-02-01",
            "journal_id": bank.id})
        self.env.cr.execute("UPDATE arcs_fund_receipt SET state='posted' WHERE id=%s", (r.id,))
        self.grant.invalidate_recordset()

    def test_default_on_for_new_grant_based_and_earmarked(self):
        self.assertTrue(self.grant.enforce_cash_availability)
        ear = self.env["arcs.grant"].create({
            "name": "E", "donor_id": self.donor.id, "agreement_number": "AG-E",
            "currency_id": self.company.currency_id.id, "funding_model": "earmarked",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 10.0})
        self.assertTrue(ear.enforce_cash_availability)
        rev = self.env["arcs.grant"].create({
            "name": "R", "donor_id": self.donor.id, "agreement_number": "AG-R",
            "currency_id": self.company.currency_id.id, "funding_model": "reimbursement",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 10.0})
        self.assertFalse(rev.enforce_cash_availability)

    def test_cannot_approve_without_receipt(self):
        e = self._exp(100.0)
        e.action_submit()
        with self.assertRaises(UserError):
            e.action_approve()

    def test_cannot_spend_more_than_received_and_post_rechecks(self):
        self._received(500.0)
        a, b = self._exp(300.0), self._exp(300.0)
        for x in (a, b):
            x.action_submit()
        a.action_approve()
        b.action_approve()                 # 300 <= 500: both pass at approval
        a.action_post()
        with self.assertRaises(UserError):  # 500 - 300 = 200 < 300
            b.action_post()
        self.assertEqual(self.grant.posted_spent_total(), 300.0)
        self.assertEqual(self.grant.available_cash(), 200.0)

    def test_switch_off_allows_spending(self):
        self.grant.enforce_cash_availability = False
        e = self._exp(100.0)
        e.action_submit()
        e.action_approve()
        e.action_post()
        self.assertEqual(e.state, "posted")
