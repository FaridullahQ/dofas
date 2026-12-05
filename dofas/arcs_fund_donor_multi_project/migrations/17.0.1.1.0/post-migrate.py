def migrate(cr, version):
    """The single 'project_id' on a donor report became the multi-select 'project_ids':
    carry every existing choice over. Odoo drops the old column afterwards."""
    cr.execute("""
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'arcs_donor_report' AND column_name = 'project_id'""")
    if not cr.fetchone():
        return
    cr.execute("""
        INSERT INTO arcs_donor_report_project_rel (report_id, project_id)
        SELECT id, project_id FROM arcs_donor_report WHERE project_id IS NOT NULL
        ON CONFLICT DO NOTHING""")
