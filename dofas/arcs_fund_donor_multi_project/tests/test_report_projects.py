from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .test_donor_multi_project import TestArcsDonorMultiProject


@tagged("post_install", "-at_install", "arcs")
class TestDonorReportProjectScope(TestArcsDonorMultiProject):
    """Total Actual follows the selected projects; none selected = whole grant."""

    def _scenario(self):
        grant = self._grant(funding_model="grant_based", amount=10000.0)
        Project = self.env["arcs.project"]
        pa = Project.create({"name": "PA", "grant_id": grant.id, "planned_cost": 3000.0,
                             "date_start": "2026-01-01", "date_end": "2026-12-31"})
        pb = Project.create({"name": "PB", "grant_id": grant.id, "planned_cost": 3000.0,
                             "date_start": "2026-01-01", "date_end": "2026-12-31"})
        pc = Project.create({"name": "PC", "grant_id": grant.id, "planned_cost": 3000.0,
                             "date_start": "2026-01-01", "date_end": "2026-12-31"})
        act_b = self.env["arcs.activity"].create({
            "name": "Act B", "project_id": pb.id, "planned_cost": 500.0,
            "date_start": "2026-02-01", "date_end": "2026-03-01"})
        return grant, pa, pb, pc, act_b

    def _posted(self, grant, amount, **kw):
        """A posted expense without the full workflow (not under test here)."""
        line = self.env["arcs.budget.line"].search([("grant_id", "=", grant.id)], limit=1) \
            or self._budget_line(grant)
        e = self.env["arcs.expense"].create(dict({
            "grant_id": grant.id, "budget_line_id": line.id, "account_id": self.exp_acc.id,
            "amount": amount, "date": "2026-06-01"}, **kw))
        self.env.cr.execute("UPDATE arcs_expense SET state='posted' WHERE id=%s", (e.id,))
        e.invalidate_recordset()
        return e

    def test_scope(self):
        grant, pa, pb, pc, act_b = self._scenario()
        self._posted(grant, 100.0, project_id=pa.id)
        self._posted(grant, 200.0, project_id=pb.id)
        self._posted(grant, 400.0, activity_id=act_b.id)   # activity only -> counts for PB
        self._posted(grant, 800.0, project_id=pc.id)
        self._posted(grant, 1600.0)                         # no project at all
        rep = self.env["arcs.donor.report"].create({"grant_id": grant.id, "report_type": "financial"})
        self.assertEqual(rep.total_actual, 3100.0)          # none selected: whole grant
        rep.project_ids = pa
        self.assertEqual(rep.total_actual, 100.0)
        rep.project_ids = pa | pb
        self.assertEqual(rep.total_actual, 700.0)           # 100 + 200 + 400 (via activity)
        self.assertIn("PA", rep.report_scope_label())
        rep.project_ids = False
        self.assertEqual(rep.total_actual, 3100.0)
        self.assertEqual(rep.report_scope_label(), "Whole grant")

    def test_project_of_another_grant_refused(self):
        grant, pa, pb, pc, act_b = self._scenario()
        other = self._grant(funding_model="earmarked", amount=5000.0)
        rep = self.env["arcs.donor.report"].create({"grant_id": other.id, "report_type": "financial"})
        with self.assertRaises(ValidationError):
            rep.project_ids = pa
