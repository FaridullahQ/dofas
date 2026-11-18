from odoo import api, fields, models


class ArcsExpenseType(models.Model):
    _inherit = "arcs.expense.type"

    quantity_unit = fields.Char(
        string="Quantity Unit", translate=True,
        help="What 'Quantity' counts for this type on the Operating Expense form "
             "- e.g. days for Per Diem, litres for Fuel Cost. Leave empty if "
             "quantity does not apply.")

    show_quantity_rate = fields.Boolean(
        string="Use Quantity x Unit Rate",
        help="Show Quantity, Unit and Unit Rate on the Operating Expense form for "
             "this type. Untick for types that are entered as a single amount.")
    show_period = fields.Boolean(
        string="Use Period From / To",
        help="Show Period From and Period To on the Operating Expense form for "
             "this type.")

    show_persons = fields.Boolean(
        string="Use Number of Persons",
        help="Show 'Number of Persons' and multiply it into the amount "
             "(persons x quantity x unit rate) - for Per Diem and Accommodation.")
    show_supplier = fields.Boolean(
        string="Use Supplier",
        help="Show the Supplier field. Untick for types paid to staff directly "
             "(salaries, per diem).")

    # type xmlid suffix -> (quantity unit or False, period, supplier, persons)
    _OPERATING_MATRIX = {
        "salaries": (False, True, False, False),
        "communication": (False, True, True, False),
        "office_running": (False, True, True, False),
        "small_repairing": (False, False, True, False),
        "winter_heating": ("litres", True, True, False),
        "transport": ("trips", False, True, False),
        "stationery": ("items", False, True, False),
        "fuel": ("litres", False, True, False),
        "per_diem": ("days", True, False, True),
        "accommodation": ("nights", True, True, True),
        "hall_fee": ("days", False, True, False),
    }

    @api.model
    def _apply_default_matrix(self, overwrite_flags=True):
        """Starting choice of which optional fields and which unit each of the
        eleven starting types uses. A unit Finance already typed is never
        replaced. Runs at install, and once on upgrade from the first release
        (see migrations), never on a routine upgrade - so later edits by
        Finance are kept."""
        for key, (unit, period, supplier, persons) in self._OPERATING_MATRIX.items():
            rec = self.env.ref("arcs_expense_type.expense_type_%s" % key,
                               raise_if_not_found=False)
            if not rec:
                continue
            vals = {}
            if overwrite_flags:
                vals.update(show_quantity_rate=bool(unit), show_period=period,
                            show_supplier=supplier, show_persons=persons)
            if unit and not rec.quantity_unit:
                vals["quantity_unit"] = unit
            if vals:
                rec.write(vals)
