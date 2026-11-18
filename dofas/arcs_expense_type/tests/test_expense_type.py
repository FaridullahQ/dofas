from psycopg2 import IntegrityError

from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install", "arcs")
class TestArcsExpenseType(TransactionCase):
    """The Expense Type is a pure, optional classification: the eleven starting
    types are loaded, codes are normalised and unique, and an expense can carry
    one - or none, exactly as every existing expense creation path does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.plan = cls.env["account.analytic.plan"].create({"name": "ARCS Grants ET"})
        cls.company.arcs_default_analytic_plan_id = cls.plan
        cls.exp_acc = cls.env["account.account"].create(
            {"name": "Programme ET", "code": "ARCSET600", "account_type": "expense"})
        donor = cls.env["arcs.donor"].create(
            {"name": "ET Donor", "code": "ET-DONOR", "donor_type": "government"})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "ET Grant", "grant_number": "GR-ET-1", "donor_id": donor.id,
            "currency_id": cls.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})
        budget = cls.env["arcs.budget"].create({"grant_id": cls.grant.id})
        cls.line = cls.env["arcs.budget.line"].create({
            "budget_id": budget.id, "name": "Operations",
            "account_ids": [(6, 0, cls.exp_acc.ids)], "planned_amount": 1000.0})

    def _expense(self, **extra):
        vals = {"grant_id": self.grant.id, "budget_line_id": self.line.id,
                "account_id": self.exp_acc.id, "amount": 100.0, "date": "2026-02-01"}
        vals.update(extra)
        return self.env["arcs.expense"].create(vals)

    def test_initial_eleven_types_are_loaded(self):
        types = self.env["arcs.expense.type"].search([])
        names = types.mapped("name")
        for expected in (
                "Salaries", "Communication", "Office Running Cost", "Small Repairing",
                "Winter Heating Cost", "Transport", "Stationery", "Fuel Cost",
                "Per Diem", "Accommodation", "Hall Fee"):
            self.assertIn(expected, names)
        self.assertEqual(
            self.env.ref("arcs_expense_type.expense_type_salaries").sequence, 10)

    def test_code_is_stored_in_capitals_and_unique(self):
        t = self.env["arcs.expense.type"].create({"name": "Training Materials", "code": " tm "})
        self.assertEqual(t.code, "TM")
        t.code = "tmx"
        self.assertEqual(t.code, "TMX")
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.env["arcs.expense.type"].create({"name": "Another", "code": "tmx"})

    def test_expense_type_is_optional_and_does_not_change_the_expense(self):
        self.assertFalse(self.env["arcs.expense"]._fields["expense_type_id"].required)
        plain = self._expense()
        self.assertFalse(plain.expense_type_id)
        fuel = self._expense(expense_type_id=self.env.ref("arcs_expense_type.expense_type_fuel").id)
        self.assertEqual(fuel.expense_type_id.code, "FUEL")
        self.assertEqual(fuel.amount, plain.amount)
        self.assertEqual(fuel.account_id, plain.account_id)

    def test_expenses_can_be_grouped_by_type(self):
        self._expense(expense_type_id=self.env.ref("arcs_expense_type.expense_type_per_diem").id)
        self._expense(expense_type_id=self.env.ref("arcs_expense_type.expense_type_per_diem").id)
        self._expense()
        groups = self.env["arcs.expense"].read_group(
            [("grant_id", "=", self.grant.id)], ["amount:sum"], ["expense_type_id"])
        by_name = {(g["expense_type_id"] or [0, "None"])[1]: g["expense_type_id_count"]
                   for g in groups}
        self.assertEqual(by_name.get("Per Diem"), 2)
        self.assertEqual(by_name.get("None"), 1)

    def test_archived_type_is_kept_by_existing_expenses(self):
        t = self.env["arcs.expense.type"].create({"name": "Temp", "code": "TMP"})
        exp = self._expense(expense_type_id=t.id)
        t.active = False
        self.assertEqual(exp.expense_type_id, t)
