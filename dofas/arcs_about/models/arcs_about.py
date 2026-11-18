from odoo import api, fields, models


class ArcsAbout(models.TransientModel):
    _name = "arcs.about"
    _description = "About & Help"

    # Still used directly by the FAQ and Support Contact form views
    # (arcs_faq_views.xml / arcs_support_contact_views.xml), which remain
    # plain act_window forms on this same model - only the old User Guide
    # form was replaced by the OWL slider, so these fields and default_get
    # stay exactly as before.
    company_name = fields.Char(readonly=True)
    company_logo = fields.Binary(readonly=True)
    company_email = fields.Char(readonly=True)
    company_phone = fields.Char(readonly=True)
    company_website = fields.Char(readonly=True)
    company_address = fields.Char(readonly=True)
    suite_version = fields.Char(readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        res.update(self._get_company_info())
        return res

    @api.model
    def get_company_info(self):
        """Same data as default_get above, exposed as a plain callable
        method - used by the User Guide slider's OWL component, which
        fetches it via a direct RPC call rather than opening a form. Drops
        the raw logo binary, which would otherwise round-trip a potentially
        large payload the slider never uses - it builds the logo's <img>
        src from company_id via the standard /web/image route instead."""
        info = self._get_company_info()
        info.pop("company_logo", None)
        return info

    @api.model
    def _get_company_info(self):
        c = self.env.company
        parts = [c.street, c.street2, c.city, c.zip, c.country_id.name]
        module = self.env["ir.module.module"].sudo().search(
            [("name", "=", "arcs_donor_management")], limit=1)
        return {
            "company_id": c.id,
            "company_name": c.name,
            "company_logo": c.logo,
            "company_email": c.email or "",
            "company_phone": c.phone or "",
            "company_website": c.website or "",
            "company_address": ", ".join([p for p in parts if p]),
            "suite_version": (module.installed_version or "17.0") if module else "17.0",
        }
