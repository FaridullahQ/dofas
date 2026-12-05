from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Start every donor's Cost Accounts list with the accounts its existing budget lines
    already use, so nothing that exists stops working. Donors can then edit the list."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    f = env["arcs.budget.line"]._fields["account_ids"]
    cr.execute("""
        INSERT INTO arcs_donor_cost_account_rel (donor_id, account_id)
        SELECT DISTINCT g.donor_id, rel.%(c2)s
          FROM arcs_budget_line bl
          JOIN arcs_grant g ON g.id = bl.grant_id
          JOIN %(rel)s rel ON rel.%(c1)s = bl.id
         WHERE g.donor_id IS NOT NULL
        ON CONFLICT DO NOTHING""" % {"rel": f.relation, "c1": f.column1, "c2": f.column2})
