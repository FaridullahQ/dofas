def migrate(cr, version):
    """Advance accounts moved from the company to each donor: give every
    existing donor the values its company had."""
    cr.execute("""
        UPDATE arcs_donor d
           SET advance_book = c.arcs_advance_book,
               advance_journal_id = c.arcs_advance_journal_id,
               advance_account_id = c.arcs_advance_account_id,
               advance_payable_account_id = c.arcs_advance_payable_account_id,
               advance_cash_account_id = c.arcs_advance_cash_account_id,
               advance_clearing_account_id = c.arcs_advance_clearing_account_id
          FROM res_company c
         WHERE c.id = d.company_id
    """)
