"""Demo area 13: compliance checklists and verifications, agreement versions,
fund release schedule."""
from datetime import timedelta

from odoo import models

# name, trigger, enforcement
WHO_CHECKS = [
    ("Invoice matches the purchase order", "expense_approval", "gate"),
    ("Supplier screened against the sanctions list", "expense_approval", "advisory"),
    ("Cost charged to the right budget line", "expense_approval", "advisory"),
    ("Receipt stamped as paid", "expense_approval", "advisory"),
    ("Beneficiary list attached", "expense_approval", "advisory"),
    ("Narrative section reviewed by the Program team", "report_submission", "gate"),
    ("Donor logo and format check", "report_submission", "advisory"),
    ("Annual audit certificate on file", "manual", "advisory"),
]


class ArcsDemoCompliance(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _gen_compliance(self, st):
        CL = self._as(st, "compliance_officer", "arcs.compliance.checklist")
        cl = CL.create({
            "name": "WHO compliance requirements", "donor_id": st["donors"]["who"].id,
            "line_ids": [(0, 0, {"name": n, "sequence": 10 * (i + 1), "required": True,
                                 "verification_trigger": t, "enforcement": e})
                         for i, (n, t, e) in enumerate(WHO_CHECKS)]})
        self._tag("checklist_who", cl)
        cl2 = CL.create({
            "name": "UNICEF compliance requirements", "donor_id": st["donors"]["unicef"].id,
            "line_ids": [(0, 0, {"name": "Child safeguarding policy signed", "required": True}),
                         (0, 0, {"name": "Quarterly beneficiary count shared", "required": False})]})
        self._tag("checklist_unicef", cl2)

        # --- one expense with five checks, one in each state; the gate stays Pending (blocked)
        e = self._expense(st, "gate_blocked", "who", "Training", 1300, "submitted", "training",
                          days_ago=2, partner="conference")
        V = self._as(st, "compliance_officer", "arcs.compliance.verification")
        verifs = {v.requirement_name: v for v in V.search(
            [("source_res_model", "=", "arcs.expense"), ("source_res_id", "=", e.id)])}
        names = [n for n, t, _g in WHO_CHECKS if t == "expense_approval"]
        verifs[names[1]].action_pass()
        verifs[names[2]].write({"flagged_reason": "Cost looks closer to the Field Travel line"})
        verifs[names[2]].action_flag()
        verifs[names[3]].write({"rejected_reason": "Stamp is missing on the receipt"})
        verifs[names[3]].action_reject()
        verifs[names[4]].write({"waived_reason": "Beneficiary list not applicable to a training fee"})
        verifs[names[4]].action_waive()
        for v in verifs.values():
            self._tag("verif_%s" % v.id, v)
        self._expect_block(st, self._as(st, "finance_manager", "arcs.expense").browse(e.id).action_approve,
                           "Compliance gate: approve an expense while a hard-gate check is still Pending")
        # --- an expense whose checks are all passed goes through
        self._expense(st, "gate_clean", "who", "Field Travel", 900, "submitted", "travel",
                      days_ago=2, partner="fuel")
        clean = st["expenses"]["gate_clean"]
        self._clear_verifs(st, clean)
        self._as(st, "finance_manager", "arcs.expense").browse(clean.id).action_approve()

        # --- agreement versions: v1 (from approval) superseded, v2 Active, v3 Draft
        who = st["grants"]["who"]
        self._new_agreement(st, who, "Amendment 1 - extended outreach")
        ag = self._as(st, "donor_officer", "arcs.grant.agreement").create({
            "grant_id": who.id, "signed_date": st["today"] - timedelta(days=5),
            "effective_date": st["today"], "notes": "Amendment 2 - waiting for the donor's signature"})
        self._tag("agreement_draft", ag)
        self._expect_block(st, self._as(st, "donor_officer", "arcs.grant.agreement").browse(ag.id).action_activate,
                           "Agreement version: activate without the signed document attached")

        # --- fund release schedule: Received / Overdue / Pending
        S = self._as(st, "finance_officer", "arcs.grant.release.schedule.line")
        for key, days, amount, note, receipt in (
                ("t1", -60, 100000, "Tranche 1 (40%)", st["receipts"]["who_t1"]),
                ("t2", -10, 75000, "Tranche 2 - late from the donor", False),
                ("t3", 60, 75000, "Tranche 3", False)):
            vals = {"grant_id": who.id, "planned_date": st["today"] + timedelta(days=days),
                    "planned_amount": amount, "notes": note}
            if receipt:
                vals["fund_receipt_id"] = receipt.id
            self._tag("release_" + key, S.create(vals))
