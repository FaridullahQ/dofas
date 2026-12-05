from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "arcs")
class TestArcsActivityState(TransactionCase):
    def test_state_label_and_chatter(self):
        Activity = self.env["arcs.activity"]
        self.assertEqual(dict(Activity._fields["state"].selection)["implemented"], "In Progress")
        self.assertIn("mail.thread", Activity._inherit)
        view = Activity.get_view(view_type="form")["arch"]
        self.assertIn("oe_chatter", view)
        self.assertIn("message_ids", view)
