from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """1.0.x -> 1.1.0: re-apply the starting field/unit choices once, now that
    every starting type has its own settings (Supplier, Persons, more units)."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["arcs.expense.type"]._apply_default_matrix()
