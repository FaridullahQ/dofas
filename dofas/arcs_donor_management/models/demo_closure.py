"""Demo area 15: grant closure (Draft / Verified / Approved) and the closed grants."""
from odoo import models


class ArcsDemoClosure(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _closure_grant(self, st, key, number, title, amount, spent):
        full = ["submit", "evidence", "approve", "activate"]
        self._grant(st, key, number, title, "who", "grant_based", amount, full)
        self._make_budget(st, key, [("Kits", "equipment", amount, "equipment")])
        self._receipt(st, key, key, amount, "Single payment", 40)
        e = self._expense(st, "cl_" + key, key, "Kits", spent, "submitted", "equipment",
                          days_ago=20, partner="coldchain")
        self._clear_verifs(st, e)
        fm = self._as(st, "finance_manager", "arcs.expense").browse(e.id)
        fm.action_approve()
        fm.action_post()

    def _gen_closure(self, st):
        Closure = self._as(st, "finance_manager", "arcs.project.closure")
        def C(role, rec):
            # arcs_closure stores its two check fields without @api.depends, so they never
            # refresh by themselves; recompute them here exactly as the compute method does.
            rec.sudo()._compute_checks()
            return self._as(st, role, "arcs.project.closure").browse(rec.id)
        # Draft (blocked): the WHO training grant still has open expenses, reports and flagged checks
        who = st["grants"]["who"]
        draft = Closure.create({"name": "Closure - %s" % who.grant_number, "grant_id": who.id})
        self._tag("closure_draft", draft)
        self._expect_block(st, C("finance_manager", draft).action_verify,
                           "Closure: verify while expenses are unposted, reports unapproved or checks flagged")
        # Verified: all posted, report approved; approval waits for the donor's acceptance
        self._closure_grant(st, "closev", "WHO-2026-052", "Community Health Worker Kits", 12000, 5000)
        rep = self._donor_report(st, "closev", "closev", "financial", "approved", period="Final")
        cv = Closure.create({"name": "Closure - WHO-2026-052", "grant_id": st["grants"]["closev"].id,
                             "final_report_id": rep.id})
        self._tag("closure_verified", cv)
        C("finance_manager", cv).action_verify()
        self._expect_block(st, C("executive_director", cv).action_approve,
                           "Closure: approve before the donor accepted the final report")
        # Approved: donor accepted the final report, grant closes
        self._closure_grant(st, "closea", "WHO-2026-051", "Hygiene Kits Distribution", 15000, 6000)
        rep = self._donor_report(st, "closea", "closea", "financial", "approved", period="Final")
        rep.write({"donor_feedback_state": "approved", "donor_feedback_date": st["today"],
                   "donor_feedback_notes": "Final report accepted"})
        ca = Closure.create({"name": "Closure - WHO-2026-051", "grant_id": st["grants"]["closea"].id,
                             "final_report_id": rep.id})
        self._tag("closure_approved", ca)
        C("finance_manager", ca).action_verify()
        C("executive_director", ca).action_approve()
        self._gen_trainer_notes(st)

    def _gen_trainer_notes(self, st):
        """Refusals that leave no record, and steps the trainer performs live."""
        E = lambda role, model, rec: self._as(st, role, model).browse(rec.id)
        self._expect_block(st, E("finance_officer", "arcs.fund.receipt", st["receipts"]["who_t2"]).action_post,
                           "Fund receipt: post without the bank voucher and attachment")
        self._expect_block(st, E("program_officer", "arcs.budget.transfer", st["transfers"]["submitted"]).action_approve,
                           "Budget transfer: approval by someone who is not a Finance Manager")

        def transfer_without_memo():
            t = self._as(st, "program_officer", "arcs.budget.transfer").create({
                "from_line_id": self._line(st, "who", "Administration").id,
                "to_line_id": self._line(st, "who", "Training").id, "amount": 100,
                "reason": "Test", "reference": "MEMO-TEST"})
            t.action_submit()
        self._expect_block(st, transfer_without_memo, "Budget transfer: submit without the approval memo attached")

        def over_budget_expense():
            self._expense(st, "over_budget", "who", "Administration", 90000, "approved", "admin")
        self._expect_block(st, over_budget_expense, "Expense: approve an amount above what the budget line has left")
        for label, text in (
                ("Project / program: close while children are still open",
                 "Open the Project 'Immunization Outreach Project' and press Close: Odoo lists the open activities and asks to close them first."),
                ("Revolving fund: send the replenishment email",
                 "Open the cycle in state Replenishment Requested and press 'Send to Donor'. Mail is not sent from demo data."),
                ("Revolving fund: the 'Funded' state",
                 "A cycle passes through Funded for an instant when the fund receipt is posted, and moves on to Utilizing by itself. Post the receipt of the Committed cycle live to show it."),
                ("Compliance: resolve the flagged and rejected checks",
                 "Open the WHO grant > Compliance Verifications, correct or waive the Flagged and Rejected items, then try closure Verify again.")):
            st["trainer_actions"].append((label, text))
