from odoo import fields, models

COST_ACCOUNT_TYPES = ("expense", "expense_direct_cost", "expense_depreciation")


class ArcsDonor(models.Model):
    _inherit = "arcs.donor"

    cost_account_ids = fields.Many2many(
        "account.account", "arcs_donor_cost_account_rel", "donor_id", "account_id",
        string="Cost Accounts",
        domain="[('account_type', 'in', %s), ('deprecated', '=', False), "
               "('company_id', '=', company_id)]" % (list(COST_ACCOUNT_TYPES),),
        help="The expense accounts of this donor. The Cost Accounts of its budget lines "
             "can only be picked from this list. Nothing is shared with other donors.")
