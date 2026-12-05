from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ArcsReferenceCodeMixin(models.AbstractModel):
    """A code typed by hand (the client's own numbering), kept next to the automatic Code.

    Optional. Always stored in upper case. When filled, it must be unique
    (per company when the model has a company)."""

    _name = "arcs.reference.code.mixin"
    _description = "Manual Reference Code"

    reference_code = fields.Char(
        string="Reference Code", copy=False, index=True, size=40,
        help="Your own code, typed by hand. Optional. It is always saved in capital letters "
             "and cannot repeat. The automatic Code is not affected.")

    @api.model
    def _normalize_reference_code(self, vals):
        if "reference_code" in vals:
            value = (vals["reference_code"] or "").strip().upper()
            vals["reference_code"] = value or False
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._normalize_reference_code(dict(v)) for v in vals_list])

    def write(self, vals):
        return super().write(self._normalize_reference_code(dict(vals)))

    @api.onchange("reference_code")
    def _onchange_reference_code(self):
        if self.reference_code:
            self.reference_code = self.reference_code.upper()

    @api.constrains("reference_code")
    def _check_reference_code_unique(self):
        for rec in self.filtered("reference_code"):
            domain = [("reference_code", "=", rec.reference_code), ("id", "!=", rec.id)]
            if "company_id" in rec._fields and rec.company_id:
                domain.append(("company_id", "=", rec.company_id.id))
            if self.sudo().with_context(active_test=False).search_count(domain):
                raise ValidationError(_(
                    "The Reference Code %(code)s is already used by another record.",
                    code=rec.reference_code))
