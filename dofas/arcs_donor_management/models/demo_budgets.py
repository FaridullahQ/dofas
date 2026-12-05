"""Demo area 5-6: budgets (versions) and internal budget transfers."""
from odoo import models

# grant key -> list of (line name, category, planned, account key)
BUDGETS = {
    "who": [
        ("Salaries", "hr", 100000, "salaries"),
        ("Vaccines & Medical Supplies", "procurement", 90000, "vaccines"),
        ("Training", "training", 30000, "training"),
        ("Field Travel", "travel", 20000, "travel"),
        ("Administration", "administration", 10000, "admin"),
    ],
    "unicef": [("Child Nutrition", "operational", 70000, "operating"),
               ("School Health", "operational", 50000, "operating")],
    "echo": [("Emergency Shelter", "equipment", 50000, "equipment"),
             ("Winter Relief", "operational", 30000, "operating")],
    "sida": [("Shared Clinic Costs", "operational", 60000, "operating")],
    "danida": [("Shared Clinic Costs", "operational", 40000, "operating")],
    "giz": [("Clinic Operations", "operational", 100000, "operating")],
    "wfp": [("Food Distribution", "logistics", 90000, "operating")],
    "adf": [("General Support", "operational", 50000, "operating")],
    "approved": [("Flood Preparedness", "equipment", 55000, "equipment")],
    "draft": [("Surveillance Staff", "hr", 30000, "salaries")],
}


class ArcsDemoBudgets(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _make_budget(self, st, gkey, lines, approve=True):
        grant = st["grants"][gkey]
        Budget = self._as(st, "donor_officer", "arcs.budget")
        budget = Budget.create({"grant_id": grant.id, "line_ids": [
            (0, 0, {"name": n, "category": c, "planned_amount": amt,
                    "account_ids": [(6, 0, [self._cost_acc(st, grant.donor_id, ak).id])]})
            for n, c, amt, ak in lines]})
        self._tag("budget_%s_v%s" % (gkey, budget.version), budget)
        if approve:
            self._as(st, "finance_manager", "arcs.budget").browse(budget.id).action_approve()
        for line in budget.line_ids:
            st["lines"][(gkey, line.name)] = line
        return budget

    def _gen_budgets(self, st):
        st["lines"], st["budgets"] = {}, {}
        for gkey, lines in BUDGETS.items():
            st["budgets"][gkey] = self._make_budget(st, gkey, lines, approve=(gkey != "draft"))

        # Budget versions on the UNICEF grant: v1 -> revision v2 (approved, v1 becomes
        # Superseded) -> revision v3 left in Draft.
        fm = self._as(st, "finance_manager", "arcs.budget")
        v1 = st["budgets"]["unicef"]
        res = fm.browse(v1.id).action_create_revision()
        v2 = fm.browse(res["res_id"])
        self._tag("budget_unicef_v2", v2)
        v2.action_approve()
        res = fm.browse(v2.id).action_create_revision()
        v3 = fm.browse(res["res_id"])
        self._tag("budget_unicef_v3", v3)
        st["budgets"]["unicef"] = v2
        # lines of the approved v2 are the ones in use from now on
        for line in v2.line_ids:
            st["lines"][("unicef", line.name)] = line

        self._gen_transfers(st)

    def _line(self, st, gkey, name):
        return st["lines"][(gkey, name)]

    def _gen_transfers(self, st):
        """One budget transfer per state, all on the WHO grant."""
        Transfer = self._as(st, "program_officer", "arcs.budget.transfer")
        po = lambda r: self._as(st, "program_officer", "arcs.budget.transfer").browse(r.id)
        fm = lambda r: self._as(st, "finance_manager", "arcs.budget.transfer").browse(r.id)
        L = lambda n: self._line(st, "who", n)
        st["transfers"] = {}

        def make(key, src, dst, amount, reason, ref, submit=False):
            t = Transfer.create({"from_line_id": L(src).id, "to_line_id": L(dst).id,
                                 "amount": amount, "reason": reason, "reference": ref})
            self._tag("transfer_" + key, t)
            if submit:
                self._attach(t, "Approval memo %s.pdf" % ref)
                po(t).action_submit()
            st["transfers"][key] = t
            return t

        make("draft", "Administration", "Training", 500,
             "Extra printing for training material", "MEMO-2026-101")
        make("submitted", "Administration", "Field Travel", 1000,
             "Fuel price increase for field visits", "MEMO-2026-102", submit=True)
        t = make("approved", "Training", "Field Travel", 3000,
                 "More field travel needed for the vaccination outreach", "MEMO-2026-103", submit=True)
        fm(t).action_approve()
        t = make("rejected", "Salaries", "Training", 5000,
                 "Move salary budget to training", "MEMO-2026-104", submit=True)
        fm(t).action_reject(reason="Salary budget cannot be reduced under the donor agreement")
        t = make("cancelled", "Administration", "Salaries", 200,
                 "Small correction", "MEMO-2026-105", submit=True)
        po(t).action_cancel(reason="Raised by mistake")
