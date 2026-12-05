from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsDonorCode(TransactionCase):
    """The donor code is made from the first letter of every word of the name."""

    def _donor(self, name, **extra):
        return self.env["arcs.donor"].create(dict(name=name, donor_type="multilateral", **extra))

    def test_initials_of_every_word(self):
        self.assertEqual(self._donor("Zeta Quantum Relief Programme").code, "ZQRP")

    def test_one_word_name_is_kept_whole(self):
        self.assertEqual(self._donor("Qwertyaid").code, "QWERTYAID")

    def test_taken_code_gets_a_number(self):
        self.assertEqual(self._donor("Kappa Lambda Mu").code, "KLM")
        self.assertEqual(self._donor("Karen Lee Moore").code, "KLM-2")

    def test_code_stays_when_name_changes(self):
        donor = self._donor("Alpha Beta Gamma")
        donor.name = "Totally Different Name"
        self.assertEqual(donor.code, "ABG")

    def test_name_without_latin_letters(self):
        self.assertEqual(self._donor("\u0628\u0646\u06cc\u0627\u062f").code, "DONOR")

    def test_explicit_code_is_kept(self):
        self.assertEqual(self._donor("Some Donor Name", code="MYCODE").code, "MYCODE")

    def test_onchange_fills_code_for_new_record(self):
        form = self.env["arcs.donor"].new({"name": "Delta Echo Foxtrot"})
        form._onchange_name_code()
        self.assertEqual(form.code, "DEF")
