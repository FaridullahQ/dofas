def migrate(cr, version):
    """Asset inventory and disposal settings moved from the company to each
    donor: give every existing donor the values its company had."""
    cr.execute("""
        UPDATE arcs_donor d
           SET asset_warehouse_id = c.asset_warehouse_id,
               asset_custody_location_id = c.asset_custody_location_id,
               asset_store_location_id = c.asset_store_location_id,
               asset_disposal_location_id = c.asset_disposal_location_id,
               asset_product_category_id = c.asset_product_category_id,
               asset_book_disposal = c.asset_book_disposal,
               asset_disposal_journal_id = c.asset_disposal_journal_id,
               asset_disposal_income_account_id = c.asset_disposal_income_account_id,
               asset_disposal_loss_account_id = c.asset_disposal_loss_account_id
          FROM res_company c
         WHERE c.id = d.company_id
    """)
