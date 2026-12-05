"""Demo area 3-4: donors and grants (all six grant states, all seven funding models)."""
from datetime import timedelta

from odoo import models

# key, code, name, type, email, website
DONORS = [
    ("who", "WHO", "World Health Organization", "multilateral", "grants@who.example.org", "https://www.who.example.org"),
    ("unicef", "UNICEF", "UNICEF Afghanistan", "multilateral", "partners@unicef.example.org", False),
    ("echo", "ECHO", "European Civil Protection and Humanitarian Aid", "government", "echo@eu.example.org", False),
    ("sida", "SIDA", "Swedish International Development Agency", "bilateral", "info@sida.example.org", False),
    ("danida", "DANIDA", "Danish International Development Agency", "bilateral", "info@danida.example.org", False),
    ("giz", "GIZ", "GIZ German Cooperation", "bilateral", "info@giz.example.org", False),
    ("wfp", "WFP", "World Food Programme", "multilateral", "info@wfp.example.org", False),
    ("adf", "ADF", "Afghan Diaspora Fund", "individual", "give@adf.example.org", False),
]


class ArcsDemoDonorsGrants(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _gen_donors(self, st):
        Donor = self._as(st, "donor_officer", "arcs.donor")
        st["donors"] = {}
        for key, code, name, dtype, email, website in DONORS:
            vals = {"name": name, "code": code, "donor_type": dtype, "email": email,
                    "reporting_frequency": "quarterly" if key != "adf" else "annual"}
            if website:
                vals["website"] = website
            st["donors"][key] = self._tag("donor_" + key, Donor.create(vals))
        # an archived donor (shows the 'archived donor cannot be used' rule)
        old = Donor.create({"name": "Former Donor Trust Fund", "code": "OLD-TRUST",
                            "donor_type": "foundation", "reporting_frequency": "final"})
        old.active = False
        self._tag("donor_old", old)
        st["donors"]["old"] = old
        # each donor gets its own journals, accounts and stock locations
        for idx, (key, *_rest) in enumerate(DONORS, start=1):
            self._donor_accounting(st, st["donors"][key], idx)
        # Donor Officer can see these donors (donor scoping)
        st["users"]["donor_officer"].sudo().write(
            {"arcs_donor_ids": [(6, 0, [d.id for d in st["donors"].values()])]})

    # ------------------------------------------------------------------ grants
    def _new_agreement(self, st, grant, version_note="Signed agreement"):
        Agreement = self._as(st, "donor_officer", "arcs.grant.agreement")
        ag = Agreement.create({
            "grant_id": grant.id, "signed_date": st["today"] - timedelta(days=100),
            "effective_date": grant.date_start, "notes": version_note})
        self._attach(ag, "Signed agreement %s.pdf" % grant.grant_number)
        ag.action_activate()
        return ag

    def _grant(self, st, key, number, title, donor, model, amount, steps,
               start=None, end=None, reason=None):
        """Create a grant and walk it through ``steps`` with the real buttons."""
        today = st["today"]
        donor_officer = self._as(st, "donor_officer")
        fm = self._as(st, "finance_manager")
        ed = self._as(st, "executive_director")
        grant = donor_officer["arcs.grant"].create({
            "name": title, "grant_number": number, "agreement_number": "AGR-" + number,
            "donor_id": st["donors"][donor].id, "funding_model": model,
            "date_start": start or today - timedelta(days=90),
            "date_end": end or today + timedelta(days=275),
            "approved_amount": amount, "currency_id": st["company"].currency_id.id,
            "reporting_frequency": "quarterly",
        })
        self._tag("grant_" + key, grant)
        g_do, g_fm, g_ed = (donor_officer["arcs.grant"].browse(grant.id),
                            fm["arcs.grant"].browse(grant.id), ed["arcs.grant"].browse(grant.id))
        for step in steps:
            if step == "submit":
                g_do.action_submit()
            elif step == "evidence":   # signed agreement proof, as the gates demand
                if grant.is_restricted:
                    self._new_agreement(st, grant)
                else:
                    self._attach(grant, "Signed donation letter %s.pdf" % number)
            elif step == "approve":
                g_fm.action_approve()
            elif step == "activate":
                g_fm.action_activate()
            elif step == "reject":
                g_fm.action_reject(reason=reason or "Returned for corrections")
            elif step == "close":
                g_fm.action_close()
            elif step == "reopen":
                g_fm.action_reopen()
            elif step == "cancel":
                g_ed.action_cancel(reason=reason or "Cancelled")
        st["grants"][key] = grant
        return grant

    def _gen_grants(self, st):
        st["grants"] = {}
        full = ["submit", "evidence", "approve", "activate"]
        g = self._grant
        # --- the training case: grant based, Active
        g(st, "who", "WHO-2026-014", "Maternal & Child Health Support 2026", "who",
          "grant_based", 250000, full)
        # --- one Active grant for each of the other six funding models
        g(st, "unicef", "UNICEF-2026-021", "Child Nutrition and School Health", "unicef",
          "donor_multi_project", 120000, full)
        g(st, "echo", "ECHO-2026-007", "Emergency Shelter and Winter Relief", "echo",
          "earmarked", 80000, full)
        g(st, "sida", "SIDA-2026-003", "Rural Clinics Consortium (Sweden share)", "sida",
          "multi_donor", 60000, full)
        g(st, "danida", "DANIDA-2026-004", "Rural Clinics Consortium (Denmark share)", "danida",
          "multi_donor", 40000, full)
        g(st, "giz", "GIZ-2026-011", "Community Health Clinics Reimbursement", "giz",
          "reimbursement", 100000, full)
        g(st, "wfp", "WFP-2026-002", "Food Assistance Revolving Fund", "wfp",
          "revolving_fund", 90000, full)
        g(st, "adf", "ADF-2026-001", "Diaspora Unrestricted Support 2026", "adf",
          "unrestricted", 50000, full)
        # --- one grant for each remaining state
        g(st, "draft", "WHO-2026-020", "Nutrition Surveillance Pilot", "who", "grant_based", 30000, [])
        g(st, "review", "UNICEF-2026-030", "Adolescent Health Clubs", "unicef", "grant_based", 45000,
          ["submit"])
        g(st, "approved", "ECHO-2026-031", "Flood Preparedness 2026", "echo", "grant_based", 55000,
          ["submit", "evidence", "approve"])
        g(st, "sentback", "WHO-2026-025", "Mobile Clinics Expansion", "who", "grant_based", 35000,
          ["submit", "evidence", "reject"], reason="Budget breakdown missing - please resubmit")
        g(st, "cancelled", "GIZ-2026-040", "Telemedicine Pilot", "giz", "grant_based", 25000,
          ["submit", "evidence", "approve", "cancel"], reason="Donor withdrew the call")
        g(st, "closed", "WHO-2025-009", "Winter Emergency Relief 2025", "who", "grant_based", 60000,
          full + ["close"], start=st["today"] - timedelta(days=500), end=st["today"] - timedelta(days=135))
        g(st, "reopened", "ADF-2025-005", "Diaspora Support 2025", "adf", "unrestricted", 20000,
          full + ["close", "reopen"], start=st["today"] - timedelta(days=400),
          end=st["today"] + timedelta(days=60))
