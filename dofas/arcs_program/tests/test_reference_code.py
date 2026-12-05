from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install", "arcs")
class TestArcsReferenceCode(TransactionCase):
    """The typed Reference Code: upper case, optional, unique, separate from Code."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.donor = cls.env["arcs.donor"].create(
            {"name": "Reference Donor", "donor_type": "multilateral", "reference_code": " un-001 "})
        cls.grant = cls.env["arcs.grant"].create({
            "name": "G", "donor_id": cls.donor.id, "agreement_number": "AG-RC",
            "currency_id": cls.env.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "approved_amount": 1000.0})

    def test_donor_reference_upper_and_code_kept(self):
        self.assertEqual(self.donor.reference_code, "UN-001")
        self.assertEqual(self.donor.code, "RD")          # automatic code is untouched
        self.donor.write({"reference_code": "abc-9"})
        self.assertEqual(self.donor.reference_code, "ABC-9")
        self.donor.write({"reference_code": "  "})
        self.assertFalse(self.donor.reference_code)

    def test_donor_reference_unique_and_optional(self):
        d2 = self.env["arcs.donor"].create({"name": "Other Donor", "donor_type": "ingo"})
        d3 = self.env["arcs.donor"].create({"name": "Third Donor", "donor_type": "ingo"})
        self.assertFalse(d2.reference_code or d3.reference_code)   # empty values never clash
        with self.assertRaises(ValidationError), mute_logger("odoo.sql_db"):
            d2.reference_code = "un-001"

    def test_program_project_activity(self):
        prog = self.env["arcs.program"].create({
            "name": "Prog", "grant_id": self.grant.id, "reference_code": "pg-1",
            "date_start": "2026-01-01", "date_end": "2026-12-31"})
        proj = self.env["arcs.project"].create({
            "name": "Proj", "grant_id": self.grant.id, "reference_code": "pj-1",
            "date_start": "2026-01-01", "date_end": "2026-12-31"})
        act = self.env["arcs.activity"].create({
            "name": "Act", "project_id": proj.id, "reference_code": "ac-1",
            "date_start": "2026-02-01", "date_end": "2026-03-01"})
        self.assertEqual((prog.reference_code, proj.reference_code, act.reference_code),
                         ("PG-1", "PJ-1", "AC-1"))
        self.assertRegex(prog.code, r"^PRG-\d{4}$")
        self.assertRegex(proj.code, r"^PRJ-\d{4}$")
        self.assertEqual(act.code, proj.code + "-A01")
        with self.assertRaises(ValidationError):
            self.env["arcs.program"].create({
                "name": "Prog2", "grant_id": self.grant.id, "reference_code": "PG-1",
                "date_start": "2026-01-01", "date_end": "2026-12-31"})
