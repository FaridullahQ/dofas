"""arcs.zone.budget_holder_id (one user) becomes budget_holder_ids (many users).

The old single value is copied into the new many-to-many table, so every
zone keeps the budget holder it already had. The old column is left in place
(Odoo does not drop it) and is simply no longer used.
"""


def migrate(cr, version):
    cr.execute("SELECT 1 FROM information_schema.columns "
               "WHERE table_name = 'arcs_zone' AND column_name = 'budget_holder_id'")
    if not cr.fetchone():
        return
    cr.execute("""
        INSERT INTO arcs_zone_budget_holder_rel (zone_id, user_id)
        SELECT id, budget_holder_id FROM arcs_zone
         WHERE budget_holder_id IS NOT NULL
        ON CONFLICT DO NOTHING
    """)
