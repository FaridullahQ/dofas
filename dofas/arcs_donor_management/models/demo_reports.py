"""Demo area 14: donor reports and department reports (every state) - helpers
here are also used by the funding-model section."""
from datetime import timedelta

from odoo import models


class ArcsDemoReports(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _clear_verifs(self, st, record):
        """The compliance officer clears the checks raised for ``record``."""
        if "arcs.compliance.verification" not in self.env:
            return
        V = self._as(st, "compliance_officer", "arcs.compliance.verification")
        for v in V.search([("source_res_model", "=", record._name),
                           ("source_res_id", "=", record.id), ("state", "=", "pending")]):
            v.action_pass()

    def _donor_report(self, st, key, gkey, rtype, upto, extra=None, period="Q3 2026", due_days=10):
        """Create a donor report and run Submit / Review / Approve as far as ``upto``."""
        st.setdefault("reports", {})
        grant = st["grants"][gkey]
        vals = {"name": "%s - %s - %s" % (grant.grant_number, rtype.replace("_", " ").title(), period),
                "grant_id": grant.id, "report_type": rtype, "period": period,
                "due_date": st["today"] + timedelta(days=due_days)}
        vals.update(extra or {})
        rep = self._as(st, "donor_officer", "arcs.donor.report").create(vals)
        self._tag("report_" + key, rep)
        f = lambda role: self._as(st, role, "arcs.donor.report").browse(rep.id)
        if upto in ("submitted", "reviewed", "approved"):
            self._attach(rep, "Financial and narrative report %s.pdf" % key)
            f("donor_officer").action_submit()
        if upto in ("reviewed", "approved"):
            self._clear_verifs(st, rep)
            f("dept_manager").action_review()
        if upto == "approved":
            f("executive_director").action_approve()
        st["reports"][key] = f("donor_officer")
        return rep

    def _gen_reports(self, st):
        st["reports"] = st.get("reports", {})
        Tmpl = self._as(st, "donor_officer", "arcs.report.template")
        t1 = Tmpl.create({"name": "WHO financial report", "donor_id": st["donors"]["who"].id,
                          "report_type": "financial", "title": "WHO Financial Report",
                          "header_note": "Prepared for the World Health Organization",
                          "footer_note": "All amounts in USD"})
        self._tag("template_who_fin", t1)
        t2 = Tmpl.create({"name": "General narrative report", "report_type": "narrative",
                          "title": "Narrative Report", "show_narrative": True, "show_budget": False})
        self._tag("template_narrative", t2)
        R = self._donor_report
        R(st, "fin_draft", "who", "financial", "draft", extra={"template_id": t1.id}, period="Q1 2026")
        R(st, "narrative_sub", "who", "narrative", "submitted", extra={"template_id": t2.id}, period="Q2 2026")
        R(st, "compliance_rev", "who", "compliance", "reviewed", period="Q2 2026")
        R(st, "variance_app", "who", "variance", "approved", period="Q2 2026")
        R(st, "asset_app", "who", "asset", "approved", period="Q2 2026")
        R(st, "fin_final", "who", "financial", "approved", period="Final 2026")
        R(st, "proc_overdue", "who", "procurement", "draft", period="Q3 2026", due_days=-5)
        # what the donor said back (separate from our own approval)
        st["reports"]["variance_app"].write({"donor_feedback_state": "approved",
                                             "donor_feedback_date": st["today"],
                                             "donor_feedback_notes": "Accepted without comments"})
        st["reports"]["asset_app"].write({"donor_feedback_state": "clarification_requested",
                                          "donor_feedback_date": st["today"],
                                          "donor_feedback_notes": "Please explain the two vehicles bought"})
        st["reports"]["fin_final"].write({"donor_feedback_state": "rejected",
                                          "donor_feedback_date": st["today"],
                                          "donor_feedback_notes": "Totals do not match our records"})
        # department reports: one per state
        D = lambda role: self._as(st, role, "arcs.department.report")
        for key, upto in (("draft", "draft"), ("submitted", "submitted"), ("reviewed", "reviewed"),
                          ("approved", "approved")):
            d = D("program_officer").create({
                "name": "Health Department report - %s" % key.title(), "grant_id": st["grants"]["who"].id,
                "period": "Q2 2026", "achievements": "4,200 children vaccinated",
                "challenges": "Road access during the rains", "lessons_learned": "Start outreach earlier",
                "outputs": "12 outreach sessions", "outcomes": "Coverage up by 8 points",
                "narrative": "<p>Quarterly narrative for the Health Department.</p>",
                "remaining_budget": 120000})
            self._tag("deptreport_" + key, d)
            if upto != "draft":
                self._attach(d, "Supporting documents %s.pdf" % key)
                D("program_officer").browse(d.id).action_submit()
            if upto in ("reviewed", "approved"):
                D("dept_manager").browse(d.id).action_review()
            if upto == "approved":
                D("executive_director").browse(d.id).action_approve()
        self._expect_block(st, D("program_officer").create({
            "name": "No attachment", "grant_id": st["grants"]["who"].id}).action_submit,
            "Department report: submit without supporting documents")
