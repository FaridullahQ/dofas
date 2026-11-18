"""arcs.program gains required Start / End dates.

A database that already has programs would refuse the new NOT NULL columns,
so they are created and back-filled here, before the model loads. Each
existing program gets the narrowest period that keeps every project it
already has valid: from its earliest project start to its latest project end;
a program without projects takes its grant's period, and one without a grant
either takes its creation date plus one year. Nothing else is changed.
"""


def migrate(cr, version):
    cr.execute("ALTER TABLE arcs_program ADD COLUMN IF NOT EXISTS date_start date")
    cr.execute("ALTER TABLE arcs_program ADD COLUMN IF NOT EXISTS date_end date")
    cr.execute("""
        UPDATE arcs_program pr
           SET date_start = COALESCE(
                   (SELECT MIN(p.date_start) FROM arcs_project p WHERE p.program_id = pr.id),
                   (SELECT g.date_start FROM arcs_grant g WHERE g.id = pr.grant_id),
                   pr.create_date::date),
               date_end = COALESCE(
                   (SELECT MAX(p.date_end) FROM arcs_project p WHERE p.program_id = pr.id),
                   (SELECT g.date_end FROM arcs_grant g WHERE g.id = pr.grant_id),
                   (pr.create_date + interval '1 year')::date)
         WHERE pr.date_start IS NULL OR pr.date_end IS NULL
    """)
