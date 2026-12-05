from odoo import fields, models


class ArcsDonor(models.Model):
    _inherit = "arcs.donor"

    asset_warehouse_id = fields.Many2one(
        "stock.warehouse", string="Asset Warehouse",
        domain="[('company_id', '=', company_id)]",
        help="Warehouse whose internal-transfer operation type moves this donor's assets.")
    asset_custody_location_id = fields.Many2one(
        "stock.location", string="Custody (In-Use) Location",
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]",
        help="Where this donor's assets live while in use with a custodian.")
    asset_store_location_id = fields.Many2one(
        "stock.location", string="Store Location",
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]",
        help="Where this donor's assets go when you click 'Move to Store'.")
    asset_disposal_location_id = fields.Many2one(
        "stock.location", string="Disposal / Loss Location",
        domain="[('usage', 'in', ('inventory', 'internal', 'customer'))]",
        help="Where this donor's disposed or lost assets are moved out to.")
    asset_product_category_id = fields.Many2one(
        "product.category", string="Asset Product Category",
        help="Category of the inventory product created for each of this donor's assets.")
    asset_book_disposal = fields.Boolean(
        string="Book Disposal Journal Entry",
        help="When ticked, disposing one of this donor's assets also posts a journal entry.")
    asset_disposal_journal_id = fields.Many2one(
        "account.journal", string="Disposal Journal",
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]")
    asset_disposal_income_account_id = fields.Many2one(
        "account.account", string="Disposal Proceeds Account",
        domain="[('deprecated', '=', False), ('company_id', '=', company_id)]")
    asset_disposal_loss_account_id = fields.Many2one(
        "account.account", string="Disposal Write-off Account",
        domain="[('deprecated', '=', False), ('company_id', '=', company_id)]")
