from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsAutoCodes(TransactionCase):
    """Program, project and activity codes are generated."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.donor = cls.env["arcs.donor"].create(
            {"name": "Donor AC", "code": "DAC", "donor_type": "multilateral"})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "G", "donor_id": cls.donor.id, "agreement_number": "AG-AC",
            "currency_id": cls.env.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})

    def _project(self, **extra):
        vals = {"name": "P", "grant_id": self.grant.id,
                "date_start": "2026-01-01", "date_end": "2026-12-31"}
        vals.update(extra)
        return self.env["arcs.project"].create(vals)

    def _activity(self, project, **extra):
        vals = {"name": "A", "project_id": project.id,
                "date_start": "2026-02-01", "date_end": "2026-03-01"}
        vals.update(extra)
        return self.env["arcs.activity"].create(vals)

    def test_program_and_project_codes_run(self):
        p1 = self._project()
        p2 = self._project()
        self.assertRegex(p1.code, r"^PRJ-\d{4}$")
        self.assertEqual(int(p2.code[4:]), int(p1.code[4:]) + 1)
        prog = self.env["arcs.program"].create({
            "name": "Prog", "grant_id": self.grant.id,
            "date_start": "2026-01-01", "date_end": "2026-12-31"})
        self.assertRegex(prog.code, r"^PRG-\d{4}$")

    def test_activity_code_follows_project(self):
        project = self._project()
        a1, a2 = self._activity(project), self._activity(project)
        self.assertEqual(a1.code, project.code + "-A01")
        self.assertEqual(a2.code, project.code + "-A02")
        other = self._project()
        self.assertEqual(self._activity(other).code, other.code + "-A01")

    def test_code_never_changes_and_copy_gets_new_code(self):
        project = self._project()
        activity = self._activity(project)
        code = activity.code
        activity.name = "Renamed"
        self.assertEqual(activity.code, code)
        self.assertNotEqual(project.copy().code, project.code)

    def test_explicit_code_is_kept(self):
        self.assertEqual(self._project(code="HAND-001").code, "HAND-001")
