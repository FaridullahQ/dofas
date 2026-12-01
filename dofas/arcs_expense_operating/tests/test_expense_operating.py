from psycopg2 import IntegrityError  # noqa: F401  (kept for parity with sibling tests)

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsExpenseOperating(TransactionCase):
    """Operating Expenses: auto-fill from Requested By / Activity, quantity x
    rate, the submit gates - and no effect at all on ordinary expenses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.plan = cls.env["account.analytic.plan"].create({"name": "ARCS Grants OP"})
        cls.company.arcs_default_analytic_plan_id = cls.plan
        cls.exp_acc = cls.env["account.account"].create(
            {"name": "Programme OP", "code": "ARCSOP600", "account_type": "expense"})
        donor = cls.env["arcs.donor"].create(
            {"name": "OP Donor", "code": "OP-DONOR", "donor_type": "government"})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "OP Grant", "grant_number": "GR-OP-1", "donor_id": donor.id,
            "currency_id": cls.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 100000.0})
        budget = cls.env["arcs.budget"].create({"grant_id": cls.grant.id})
        cls.line = cls.env["arcs.budget.line"].create({
            "budget_id": budget.id, "name": "Operations",
            "account_ids": [(6, 0, cls.exp_acc.ids)], "planned_amount": 100000.0})
        Zone = cls.env["arcs.zone"]
        cls.hq = Zone.create({"name": "HQ OP", "code": "HQOP", "kind": "hq"})
        cls.region = Zone.create(
            {"name": "Region OP", "code": "RGOP", "kind": "zone", "parent_id": cls.hq.id})
        cls.holder = cls.env["res.users"].create(
            {"name": "Holder OP", "login": "holder_op@example.com"})
        cls.province = Zone.create({
            "name": "Province OP", "code": "PVOP", "kind": "province",
            "parent_id": cls.region.id, "budget_holder_ids": [(6, 0, cls.holder.ids)]})
        cls.dept = cls.env["hr.department"].create(
            {"name": "Dept OP", "zone_id": cls.province.id})
        cls.manager = cls.env["hr.employee"].create({"name": "Manager OP"})
        cls.dept.manager_id = cls.manager
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Requester OP", "department_id": cls.dept.id})
        cls.program = cls.env["arcs.program"].create(
            {"date_start": "2000-01-01", "date_end": "2099-12-31", "name": "Program OP", "code": "PR-OP"})
        cls.project = cls.env["arcs.project"].create({
            "name": "Project OP", "code": "PJ-OP", "grant_id": cls.grant.id,
            "date_start": "2026-01-01", "date_end": "2026-12-31"})
        cls.activity = cls.env["arcs.activity"].create({
            "name": "Activity OP", "project_id": cls.project.id,
            "date_start": "2026-01-01", "date_end": "2026-12-31"})
        cls.type_fuel = cls.env.ref("arcs_expense_type.expense_type_fuel", raise_if_not_found=False) \
            or cls.env["arcs.expense.type"].search([("code", "=", "FUEL")], limit=1)

    def _expense(self, operating=True, **extra):
        vals = {"grant_id": self.grant.id, "budget_line_id": self.line.id,
                "account_id": self.exp_acc.id, "amount": 100.0, "date": "2026-02-01",
                "is_operating": operating}
        vals.update(extra)
        return self.env["arcs.expense"].create(vals)

    def _attach(self, expense):
        return self.env["ir.attachment"].create({
            "name": "proof.txt", "raw": b"x", "res_model": "arcs.expense", "res_id": expense.id})

    # ---------------------------------------------------------- auto-fill
    def test_requested_by_fills_unit(self):
        e = self.env["arcs.expense"].new({"is_operating": True, "requested_by": self.employee.id})
        e._onchange_requested_by_unit()
        self.assertEqual(e.department_id, self.dept)
        self.assertEqual(e.zone_id, self.province)
        self.assertEqual(e.region_id, self.region)
        self.assertEqual(e.department_manager_id, self.manager)
        self.assertEqual(e.budget_holder_id, self.holder)

    def test_activity_fills_project_and_program(self):
        self.project.program_id = self.program
        e = self.env["arcs.expense"].new({"is_operating": True, "activity_id": self.activity.id})
        e._onchange_activity_unit()
        self.assertEqual(e.project_id, self.project)
        self.assertEqual(e.program_id, self.program)
        self.assertEqual(e.grant_id, self.grant)

    def test_default_requested_by_only_for_operating_context(self):
        user = self.env.user
        emp = self.env["hr.employee"].create({"name": "Me OP", "user_id": user.id})
        Expense = self.env["arcs.expense"]
        self.assertEqual(
            Expense.with_context(default_is_operating=True).default_get(["requested_by"]
                                                                        ).get("requested_by"),
            user.employee_id.id)
        self.assertFalse(Expense.default_get(["requested_by"]).get("requested_by"))
        self.assertTrue(emp)

    def test_standard_expense_unaffected_by_onchanges(self):
        e = self.env["arcs.expense"].new({"requested_by": self.employee.id})
        e._onchange_requested_by_unit()
        self.assertFalse(e.department_id)
        self.assertFalse(e.zone_id)

    # ---------------------------------------------------- quantity x rate
    def test_quantity_times_rate(self):
        e = self.env["arcs.expense"].new(
            {"is_operating": True, "quantity": 12.0, "unit_rate": 2.5, "amount": 1.0})
        e._onchange_quantity_rate()
        self.assertEqual(e.amount, 30.0)

    def test_amount_stays_editable_without_quantity(self):
        e = self.env["arcs.expense"].new({"is_operating": True, "amount": 77.0})
        e._onchange_quantity_rate()
        self.assertEqual(e.amount, 77.0)

    def test_constraints(self):
        with self.assertRaises(ValidationError):
            self._expense(period_from="2026-03-10", period_to="2026-03-01")
        with self.assertRaises(ValidationError):
            self._expense(quantity=-1.0)

    def test_default_units(self):
        units = {t.code: t.quantity_unit for t in self.env["arcs.expense.type"].search([])}
        self.assertEqual(units.get("FUEL"), "litres")
        self.assertEqual(units.get("PD"), "days")
        self.assertEqual(units.get("ACC"), "nights")
        self.assertEqual(units.get("TRN"), "trips")
        self.assertEqual(units.get("STA"), "items")

    # ------------------------------------------------------- submit gates
    def test_submit_requires_type_description_attachment(self):
        e = self._expense()
        with self.assertRaises(UserError):
            e.action_submit()
        e.expense_type_id = self.type_fuel
        e.quantity, e.unit_rate = 10.0, 10.0
        with self.assertRaises(UserError):
            e.action_submit()
        e.description = "March fuel"
        with self.assertRaises(UserError):
            e.action_submit()
        self._attach(e)
        e.invalidate_recordset(["attachment_count"])
        e.action_submit()
        self.assertEqual(e.state, "submitted")

    def test_standard_expense_submits_without_gates(self):
        e = self._expense(operating=False)
        e.action_submit()
        self.assertEqual(e.state, "submitted")

    def test_operating_action_is_filtered(self):
        action = self.env.ref("arcs_expense_operating.action_arcs_operating_expense")
        op = self._expense()
        std = self._expense(operating=False)
        found = self.env["arcs.expense"].search(
            [("id", "in", (op | std).ids)] + eval(action.domain))  # noqa: S307
        self.assertEqual(found, op)

    # ------------------------------------------- visibility flags per type
    # code: (unit, quantity/rate, period, persons, supplier)
    MATRIX = {
        "SAL": (False, False, True, False, False),
        "COM": (False, False, True, False, True),
        "ORC": (False, False, True, False, True),
        "REP": (False, False, False, False, True),
        "HEAT": ("litres", True, True, False, True),
        "TRN": ("trips", True, False, False, True),
        "STA": ("items", True, False, False, True),
        "FUEL": ("litres", True, False, False, True),
        "PD": ("days", True, True, True, False),
        "ACC": ("nights", True, True, True, True),
        "HALL": ("days", True, False, False, True),
    }

    def _type(self, code):
        return self.env["arcs.expense.type"].search([("code", "=", code)], limit=1)

    def test_every_starting_type_matches_the_matrix(self):
        for code, (unit, qty, period, persons, supplier) in self.MATRIX.items():
            t = self._type(code)
            self.assertTrue(t, code)
            self.assertEqual(t.show_quantity_rate, qty, code)
            self.assertEqual(t.show_period, period, code)
            self.assertEqual(t.show_persons, persons, code)
            self.assertEqual(t.show_supplier, supplier, code)
            self.assertEqual(t.quantity_unit or False, unit, code)

    def test_scenario_per_type_submit_gates(self):
        """Every type: submit is refused until exactly what its form shows is
        filled, then goes through."""
        for code, (unit, qty, period, persons, supplier) in self.MATRIX.items():
            e = self._expense(expense_type_id=self._type(code).id,
                              description="Scenario %s" % code)
            self._attach(e)
            e.invalidate_recordset(["attachment_count"])
            if qty:
                with self.assertRaises(UserError, msg=code):
                    e.action_submit()
                e.write({"quantity": 2.0, "unit_rate": 50.0})
            if period:
                with self.assertRaises(UserError, msg=code):
                    e.action_submit()
                e.write({"period_from": "2026-03-01", "period_to": "2026-03-31"})
            e.action_submit()
            self.assertEqual(e.state, "submitted", code)

    def test_persons_multiply_for_per_diem_and_accommodation(self):
        for code, expected in (("PD", 3 * 5 * 1500.0), ("ACC", 3 * 5 * 1500.0)):
            e = self.env["arcs.expense"].new({
                "is_operating": True, "expense_type_id": self._type(code).id,
                "persons": 3, "quantity": 5.0, "unit_rate": 1500.0})
            e._onchange_quantity_rate()
            self.assertEqual(e.amount, expected, code)

    def test_persons_ignored_for_other_types(self):
        e = self.env["arcs.expense"].new({
            "is_operating": True, "expense_type_id": self._type("FUEL").id,
            "persons": 3, "quantity": 10.0, "unit_rate": 5.0})
        e._onchange_quantity_rate()
        self.assertEqual(e.amount, 50.0)

    def test_type_change_clears_unused_fields(self):
        sal = self._type("SAL")
        partner = self.env["res.partner"].create({"name": "Vendor OP"})
        e = self.env["arcs.expense"].new({
            "is_operating": True, "expense_type_id": sal.id, "persons": 4,
            "quantity": 5.0, "unit_rate": 2.0, "period_from": "2026-03-01",
            "partner_id": partner.id})
        e._onchange_expense_type_unit()
        self.assertEqual(e.quantity, 0.0)
        self.assertEqual(e.unit_rate, 0.0)
        self.assertEqual(e.persons, 1)
        self.assertFalse(e.partner_id)  # Salaries has no supplier
        self.assertEqual(str(e.period_from), "2026-03-01")  # Salaries uses the period

    def test_type_change_keeps_used_fields(self):
        partner = self.env["res.partner"].create({"name": "Fuel Station OP"})
        e = self.env["arcs.expense"].new({
            "is_operating": True, "expense_type_id": self._type("FUEL").id,
            "quantity": 5.0, "unit_rate": 2.0, "partner_id": partner.id})
        e._onchange_expense_type_unit()
        self.assertEqual(e.quantity, 5.0)
        self.assertEqual(e.unit_rate, 2.0)
        self.assertEqual(e.partner_id, partner)

    def test_negative_persons_rejected(self):
        with self.assertRaises(ValidationError):
            self._expense(persons=-1)
