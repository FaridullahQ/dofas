"""Demo area 12: the funding models - earmarked, one donor / many projects,
multi-donor shared costs, reimbursement claims, revolving-fund cycles."""
from datetime import timedelta

from odoo import models


class ArcsDemoFundingModels(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _gen_funding_models(self, st):
        st["claims"], st["cycles"], st["shared"] = {}, {}, {}
        self._gen_earmarked(st)
        self._gen_donor_multi_project(st)
        self._gen_multi_donor(st)
        self._gen_reimbursement(st)
        self._gen_revolving(st)
        self._gen_unrestricted(st)

    # ------------------------------------------------------------ earmarked
    def _gen_earmarked(self, st):
        prog = self._program(st, "shelter", "SHL-2026", "Emergency Shelter Program", "echo",
                             "Emergency Shelter", 50000)
        proj = self._project(st, "shelter1", "SHL-2026-001", "Shelter Kits Project", prog, 30000)
        act = self._activity(st, "shelterkits", "Emergency Shelter Kits", proj, 20000, "implement")
        extra = {"project_id": proj.id, "activity_id": act.id}
        self._expense(st, "ear_posted", "echo", "Emergency Shelter", 8000, "posted", "equipment",
                      days_ago=20, partner="coldchain", extra=dict(extra))
        # blocked: 25,000 is more than the 12,000 left on the named activity
        e = self._expense(st, "ear_blocked", "echo", "Emergency Shelter", 25000, "submitted",
                          "equipment", days_ago=4, partner="coldchain", extra=dict(extra))
        fm = self._as(st, "finance_manager", "arcs.expense").browse(e.id)
        self._expect_block(st, fm.action_approve,
                           "Earmarked grant: approve an expense bigger than what the named activity has left")

    # ------------------------------------------- one donor, several projects
    def _gen_donor_multi_project(self, st):
        prog = self._program(st, "nutrition", "NUT-2026", "Child Nutrition Program", "unicef",
                             "Child Nutrition", 70000)
        p1 = self._project(st, "nut1", "NUT-2026-001", "Nutrition Clinics Project", prog, 45000)
        p2 = self._project(st, "nut2", "NUT-2026-002", "School Meals Project", prog, 25000)
        self._expense(st, "dmp_posted", "unicef", "Child Nutrition", 6000, "posted", "operating",
                      days_ago=18, partner="fuel", extra={"project_id": p1.id})
        e = self._expense(st, "dmp_blocked", "unicef", "Child Nutrition", 26000, "submitted",
                          "operating", days_ago=3, partner="fuel", extra={"project_id": p2.id})
        fm = self._as(st, "finance_manager", "arcs.expense").browse(e.id)
        self._expect_block(st, fm.action_approve,
                           "One donor / many projects: approve an expense above the project's own planned cost")
        self._expect_block(st, lambda: self._as(st, "program_officer", "arcs.project").create({
            "name": "Too Big Project", "code": "NUT-2026-099", "program_id": prog.id,
            "grant_id": st["grants"]["unicef"].id, "planned_cost": 200000,
            "date_start": prog.grant_id.date_start, "date_end": prog.grant_id.date_end}),
            "One donor / many projects: plan projects above the grant's approved amount")

    # ---------------------------------------------------------- multi-donor
    def _gen_multi_donor(self, st):
        P = self._as(st, "program_officer", "arcs.multi.donor.project")
        sida, danida = st["grants"]["sida"], st["grants"]["danida"]
        # a Closed project first (same two grants may join the next one once it is closed)
        old = P.create({"name": "Clinics Consortium 2025 (closed)", "description": "Previous phase",
                        "member_ids": [(0, 0, {"grant_id": sida.id, "allocation_pct": 50}),
                                       (0, 0, {"grant_id": danida.id, "allocation_pct": 50})]})
        self._tag("mdp_closed", old)
        old.action_activate()
        old.action_close()
        # the Draft project (no members yet)
        draft = P.create({"name": "Mobile Clinics Consortium (planned)", "description": "Not started"})
        self._tag("mdp_draft", draft)
        self._expect_block(st, draft.action_activate,
                           "Multi-donor project: activate with fewer than two member grants")
        # the Active project: SIDA 60 / DANIDA 40
        proj = P.create({"name": "Rural Clinics Consortium", "description": "Sweden 60% / Denmark 40%",
                         "member_ids": [(0, 0, {"grant_id": sida.id, "allocation_pct": 60}),
                                        (0, 0, {"grant_id": danida.id, "allocation_pct": 40})]})
        self._tag("mdp_active", proj)
        proj.action_activate()
        st["mdp"] = proj
        line = {"sida": self._line(st, "sida", "Shared Clinic Costs"),
                "danida": self._line(st, "danida", "Shared Clinic Costs")}
        Cost = self._as(st, "finance_officer", "arcs.multi.donor.shared.cost")

        def cost(key, total, text, days_ago, override=None):
            c = Cost.create({"project_id": proj.id, "description": text, "total_amount": total,
                             "date": st["today"] - timedelta(days=days_ago),
                             "currency_id": st["company"].currency_id.id})
            self._tag("shared_" + key, c)
            for m in proj.member_ids:
                key_g = "sida" if m.grant_id == sida else "danida"
                c.write({"split_line_ids": [(0, 0, {
                    "member_id": m.id, "allocation_pct": override or m.allocation_pct,
                    "budget_line_id": line[key_g].id, "account_id": self._cost_acc(st, m.grant_id.donor_id, "operating").id})]})
            st["shared"][key] = c
            return c

        cost("draft", 5000, "Clinic generator fuel - being prepared", 6)
        c = cost("split", 10000, "Clinic building repairs (60 / 40)", 12)
        c.action_split()
        c = cost("posted", 8000, "Joint staff training (agreed 50 / 50)", 25, override=50)
        c.action_split()
        # the shares are spent little by little: each Create Expense draws part of a line's share
        for sl in c.split_line_ids:
            exp = self._shared_expense(st, sl, sl.amount, days_ago=24)
            exp.write({"zone_id": st["zones"]["kabul"].id, "department_id": st["depts"]["health"].id})
            self._attach(exp, "Invoice shared cost %s.pdf" % exp.id)
            self._tag("expense_shared_%s" % exp.id, exp)
            self._as(st, "finance_officer", "arcs.expense").browse(exp.id).action_submit()
            fm = self._as(st, "finance_manager", "arcs.expense").browse(exp.id)
            fm.action_approve()
            fm.action_post()
        self._as(st, "finance_officer", "arcs.multi.donor.shared.cost").browse(c.id).action_close()
        c = cost("cancelled", 3000, "Duplicate entry", 8)
        c.action_cancel()
        # the Split cost: part of each share is spent so far (a draft expense each); the rest stays reserved
        for sl in st["shared"]["split"].split_line_ids:
            exp = self._shared_expense(st, sl, sl.amount * 0.25, days_ago=5)
            exp.write({"zone_id": st["zones"]["kabul"].id, "department_id": st["depts"]["health"].id})

    def _shared_expense(self, st, line, amount, days_ago):
        wiz = self._as(st, "finance_officer", "arcs.multi.donor.shared.cost.expense.wizard").create({
            "line_id": line.id, "amount": amount, "date": st["today"] - timedelta(days=days_ago)})
        action = wiz.action_create()
        return self.env["arcs.expense"].browse(action["res_id"])

    # --------------------------------------------------------- reimbursement
    def _gen_reimbursement(self, st):
        Claim = self._as(st, "finance_officer", "arcs.reimbursement.claim")
        gid = st["grants"]["giz"].id

        def claim(key, spend, upto, reason=None):
            c = Claim.create({"grant_id": gid})
            self._tag("claim_" + key, c)
            for i, (amount, ustate) in enumerate(spend):
                self._expense(st, "clm_%s_%d" % (key, i), "giz", "Clinic Operations", amount, ustate,
                              "operating", days_ago=40 - 3 * i, partner="fuel",
                              extra={"reimbursement_claim_id": c.id})
            f = lambda role: self._as(st, role, "arcs.reimbursement.claim").browse(c.id)
            if upto in ("submitted", "approved", "rejected", "funded", "reported"):
                self._attach(c, "Proof package %s.pdf" % key)
                f("finance_officer").action_submit()
            if upto in ("approved", "funded", "reported"):
                f("finance_manager").action_validate_approve()
            if upto == "rejected":
                f("finance_manager").write({"validation_notes": reason})
                f("finance_manager").action_validate_reject()
            if upto in ("funded", "reported"):
                self._receipt(st, "claim_" + key, "giz", c.claimed_amount, "Reimbursement %s" % key, 10,
                              extra={"reimbursement_claim_id": c.id})
            if upto == "reported":
                self._donor_report(st, "claim_final", "giz", "financial", "approved",
                                   extra={"reimbursement_claim_id": c.id}, period="Claim 6")
            if upto == "cancelled":
                f("finance_officer").action_cancel(reason="Claim no longer needed")
            st["claims"][key] = f("finance_officer")
            return c

        claim("compiling", [(12000, "posted")], "compiling")
        claim("submitted", [(8000, "approved")], "submitted")
        claim("approved", [(9000, "posted")], "approved")
        claim("rejected", [(6000, "posted")], "rejected",
              reason="Two invoices are not stamped - please add proof of payment")
        claim("funded", [(15000, "posted")], "funded")
        claim("reported", [(10000, "posted")], "reported")
        claim("cancelled", [], "cancelled")
        self._expect_block(st, lambda: self._as(st, "finance_officer", "arcs.reimbursement.claim").browse(
            st["claims"]["compiling"].id).action_submit(),
            "Reimbursement claim: submit without the proof attachment")
        self._expect_block(st, lambda: self._as(st, "finance_manager", "arcs.grant").browse(gid).action_close(),
                           "Reimbursement grant: close while claims are still open")

    # ------------------------------------------------------------- revolving
    def _cycle(self, st, key, gkey, amount, upto, spend=(), reason=None):
        """Walk one revolving-fund cycle with the real buttons up to ``upto``:
        draft / committed / utilizing / reporting / replenishment / closed / cancelled."""
        grant = st["grants"][gkey]
        line = self._line(st, gkey, "Food Distribution")
        Cycle = self._as(st, "finance_manager", "arcs.revolving.cycle")
        cyc = Cycle.create({
            "grant_id": grant.id, "description": "Tranche %s" % key,
            "amount_committed": amount, "percentage_committed": amount / grant.approved_amount,
            "allocation_line_ids": [(0, 0, {"budget_line_id": line.id, "amount": amount})]})
        self._tag("cycle_" + key, cyc)
        f = lambda: self._as(st, "finance_manager", "arcs.revolving.cycle").browse(cyc.id)
        if upto == "cancelled":
            f().action_cancel(reason=reason or "Replaced by a smaller tranche")
        order = ["draft", "committed", "utilizing", "reporting", "replenishment", "closed"]
        rank = order.index(upto) if upto in order else -1
        if rank >= 1:
            f().action_commit()
        if rank >= 2:
            self._receipt(st, "cycle_" + key, gkey, amount, "Cycle %s" % key, 30,
                          extra={"revolving_cycle_id": cyc.id})
            for i, amt in enumerate(spend):
                self._expense(st, "cyc_%s_%d" % (key, i), gkey, "Food Distribution", amt, "posted",
                              "operating", days_ago=20 - 3 * i, partner="fuel",
                              extra={"revolving_cycle_id": cyc.id})
        if rank >= 3:
            self._donor_report(st, "cycle_" + key, gkey, "fund_utilization",
                               "submitted" if rank == 3 else "approved",
                               extra={"revolving_cycle_id": cyc.id}, period="Cycle %s" % key)
        if rank >= 4:
            f().action_request_replenishment()
        if rank >= 5:
            f().action_close()
        st["cycles"][key] = f()
        return cyc

    def _gen_revolving(self, st):
        # main grant: cancelled -> closed -> now Utilizing
        self._cycle(st, "w1", "wfp", 10000, "cancelled")
        self._cycle(st, "w2", "wfp", 30000, "closed", spend=(12000, 9000))
        self._cycle(st, "w3", "wfp", 25000, "utilizing", spend=(7000,))
        self._expect_block(st, lambda: self._as(st, "finance_manager", "arcs.revolving.cycle").create({
            "grant_id": st["grants"]["wfp"].id, "amount_committed": 5000}),
            "Revolving fund: open a second cycle while one is still open")
        self._expect_block(st, lambda: self._as(st, "finance_manager", "arcs.grant").browse(
            st["grants"]["wfp"].id).action_close(), "Revolving grant: close while a cycle is open")
        # one small grant for each other open state (only one open cycle per grant)
        full = ["submit", "evidence", "approve", "activate"]
        for gkey, number, state in (("wfp_draft", "WFP-2026-003", "draft"),
                                    ("wfp_commit", "WFP-2026-004", "committed"),
                                    ("wfp_report", "WFP-2026-005", "reporting"),
                                    ("wfp_repl", "WFP-2026-006", "replenishment")):
            self._grant(st, gkey, number, "Revolving Fund Pilot - cycle %s" % state, "wfp",
                        "revolving_fund", 20000, full)
            self._make_budget(st, gkey, [("Food Distribution", "logistics", 20000, "operating")])
            self._cycle(st, gkey, gkey, 8000, state, spend=(3000,) if state in ("reporting", "replenishment") else ())

    # ----------------------------------------------------------- unrestricted
    def _gen_unrestricted(self, st):
        st["grants"]["adf"].sudo().write({
            "donor_suggestion": "Please use part of the gift for the girls' school library."})
        self._expense(st, "adf_posted", "adf", "General Support", 4000, "posted", "operating",
                      days_ago=15, partner="stationery")
        self._expense(st, "adf_submitted", "adf", "General Support", 1500, "submitted", "operating",
                      days_ago=2, partner="stationery")
