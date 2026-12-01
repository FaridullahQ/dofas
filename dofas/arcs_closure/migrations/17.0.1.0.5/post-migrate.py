from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Give every record still named 'New' its sequence number, oldest first."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    Model = env["arcs.project.closure"]
    records = Model.search([("name", "=", "New")], order="id")
    for rec in records:
        rec.name = env["ir.sequence"].next_by_code("arcs.project.closure") or rec.name
