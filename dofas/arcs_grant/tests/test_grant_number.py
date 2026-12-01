from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsGrantNumber(TransactionCase):
    """Grant Number is generated: GRNT-<donor code>-<agreement number>-<running number>."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.donor = cls.env["arcs.donor"].create(
            {"name": "Donor GN", "code": "DGN", "donor_type": "multilateral"})
        cls.other = cls.env["arcs.donor"].create(
            {"name": "Other GN", "code": "OGN", "donor_type": "multilateral"})

    def _grant(self, donor, agreement="AG-2026-014", **extra):
        vals = {
            "name": "G", "donor_id": donor.id, "agreement_number": agreement,
            "currency_id": self.env.company.currency_id.id, "funding_model": "grant_based",
            "date_start": "2026-01-01", "date_end": "2027-12-31", "approved_amount": 1000.0}
        vals.update(extra)
        return self.env["arcs.grant"].create(vals)

    def test_running_number_grows_across_agreements(self):
        self.assertEqual(self._grant(self.donor, "AG-A").grant_number, "GRNT-DGN-AG-A-001")
        self.assertEqual(self._grant(self.donor, "AG-B").grant_number, "GRNT-DGN-AG-B-002")
        self.assertEqual(self._grant(self.donor, "AG-C").grant_number, "GRNT-DGN-AG-C-003")
        # another donor counts on its own
        self.assertEqual(self._grant(self.other, "AG-D").grant_number, "GRNT-OGN-AG-D-001")

    def test_number_never_changes(self):
        grant = self._grant(self.donor)
        number = grant.grant_number
        grant.agreement_number = "AG-OTHER"
        self.assertEqual(grant.grant_number, number)

    def test_agreement_number_needed_to_generate(self):
        with self.assertRaises(UserError):
            self._grant(self.donor, agreement=False)

    def test_taken_running_number_is_skipped(self):
        self._grant(self.donor, "AG-T", grant_number="GRNT-DGN-AG-T-001")
        self.assertEqual(self._grant(self.donor, "AG-U").grant_number, "GRNT-DGN-AG-U-002")
