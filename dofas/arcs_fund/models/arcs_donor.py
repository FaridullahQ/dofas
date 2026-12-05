from odoo import fields, models


class ArcsDonor(models.Model):
    _inherit = "arcs.donor"

    bank_journal_ids = fields.Many2many(
        "account.journal", "arcs_donor_bank_journal_rel", "donor_id", "journal_id",
        string="Bank / Cash Journals", domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help="The bank / cash journals of this donor. Fund receipts, advance payments and "
             "settlements of this donor's grants can only use these journals.")
    receipt_account_id = fields.Many2one(
        "account.account", string="Receipt Source Account",
        domain="[('deprecated', '=', False), ('account_type', '=', 'asset_cash'), ('company_id', '=', company_id)]",
        help="Account proposed as the Income / Source Account on this donor's fund receipts.")
