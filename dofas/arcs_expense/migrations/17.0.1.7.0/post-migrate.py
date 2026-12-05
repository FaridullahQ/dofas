def migrate(cr, version):
    """Expense journal / clearing account moved from the company to each donor:
    give every existing donor the values its company had."""
    cr.execute("""
        UPDATE arcs_donor d
           SET expense_journal_id = c.arcs_expense_journal_id,
               expense_clearing_account_id = c.arcs_expense_clearing_account_id
          FROM res_company c
         WHERE c.id = d.company_id
           AND d.expense_journal_id IS NULL AND d.expense_clearing_account_id IS NULL
    """)
