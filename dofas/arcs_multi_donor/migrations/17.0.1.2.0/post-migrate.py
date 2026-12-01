def migrate(cr, version):
    """Shared costs split before 17.0.1.2.0 created all their expenses at
    once and reserved nothing: link those expenses to their split line (the
    line that used to point at them) and mark the cost as not pooled."""
    cr.execute("""
        UPDATE arcs_expense e
           SET shared_cost_line_id = l.id
          FROM arcs_multi_donor_shared_cost_line l
         WHERE l.expense_id = e.id AND e.shared_cost_line_id IS NULL
    """)
    cr.execute("""
        UPDATE arcs_multi_donor_shared_cost
           SET pooled = FALSE
         WHERE state IN ('split', 'posted')
    """)
