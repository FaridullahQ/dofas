"""Demo area 12: asset register (In Use, In Store, Transferred, Disposed, Lost)."""
from datetime import timedelta

from odoo import models


class ArcsDemoAssets(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _gen_assets(self, st):
        st["assets"] = {}
        exp = st["expenses"]["acq_refrigerators"]        # the 21,000 posted expense
        store = exp.grant_id.donor_id.asset_store_location_id
        custodian = self.env["res.partner"].sudo().create({"name": "Nangarhar Provincial Health Office"})
        self._tag("partner_health_office", custodian)

        def new(n):
            return self._as(st, "procurement_officer", "arcs.asset").create({
                "name": "Solar Vaccine Refrigerator FR-%03d" % n, "category": "equipment",
                "grant_id": exp.grant_id.id, "project_id": exp.project_id.id, "expense_id": exp.id,
                "acquisition_date": st["today"] - timedelta(days=7), "acquisition_cost": 4200,
                "serial_number": "SOLAR-FR-%03d" % n, "quantity": 1,
                "location_note": "Kabul central cold store", "description": "Solar-powered vaccine refrigerator"})

        mgr = lambda a: self._as(st, "finance_manager", "arcs.asset").browse(a.id)
        for n in range(1, 6):
            a = new(n)
            self._tag("asset_fr%d" % n, a)
            st["assets"]["fr%d" % n] = a
        # FR-001 stays In Use
        # FR-002: In Store (real stock move into the store location)
        mgr(st["assets"]["fr2"]).action_set_in_store()
        # FR-003: Transferred to a provincial office (wizard)
        a3 = mgr(st["assets"]["fr3"])
        res = a3.action_transfer()
        wiz = self._as(st, "finance_manager", "arcs.asset.transfer.wizard").with_context(
            **res["context"]).create({
                "asset_id": a3.id, "dest_location_id": store.id, "custodian_id": custodian.id,
                "reference": "TRF-2026-001"})
        wiz.action_confirm()
        # FR-004: Disposed (sold)
        a4 = mgr(st["assets"]["fr4"])
        res = a4.action_dispose()
        wiz = self._as(st, "finance_manager", "arcs.asset.dispose.wizard").with_context(
            **res["context"]).create({
                "asset_id": a4.id, "disposal_method": "sold", "disposal_value": 1000,
                "reference": "DISP-2026-001"})
        wiz.action_confirm()
        # FR-005: Lost
        a5 = mgr(st["assets"]["fr5"])
        res = a5.action_mark_lost()
        wiz = self._as(st, "finance_manager", "arcs.asset.lost.wizard").with_context(
            **res["context"]).create({"asset_id": a5.id, "reason": "Stolen during transport to the district"})
        wiz.action_confirm()
