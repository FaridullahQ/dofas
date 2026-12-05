"""Demo area 9: standard expenses (every state) and operating expenses (every type)."""
from datetime import timedelta

from odoo import models


class ArcsDemoExpenses(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _expense(self, st, key, gkey, line, amount, upto, account, days_ago=5,
                 partner=None, extra=None, reason=None, creator="finance_officer"):
        """Create an expense and run the real buttons up to ``upto``
        (draft / submitted / approved / posted / cancelled / rejected)."""
        vals = {
            "grant_id": st["grants"][gkey].id,
            "budget_line_id": self._line(st, gkey, line).id,
            "amount": amount, "date": st["today"] - timedelta(days=days_ago),
            "account_id": self._cost_acc(st, st["grants"][gkey].donor_id, account).id,
            "partner_id": st["vendors"][partner].id if partner else False,
            "zone_id": st["zones"]["kabul"].id,
            "department_id": st["depts"]["health"].id,
        }
        vals.update(extra or {})
        exp = self._as(st, creator, "arcs.expense").create(vals)
        self._tag("expense_" + key, exp)
        fo = lambda: self._as(st, "finance_officer", "arcs.expense").browse(exp.id)
        fm = lambda: self._as(st, "finance_manager", "arcs.expense").browse(exp.id)
        if upto in ("submitted", "approved", "posted", "rejected"):
            if "attachment_count" in exp._fields:
                self._attach(exp, "Invoice %s.pdf" % key)
            fo().action_submit()
        if upto in ("approved", "posted"):
            fm().action_approve()
        if upto == "posted":
            fm().action_post()
        if upto == "rejected":
            fm().action_reject(reason=reason or "Invoice does not match the order")
        if upto == "cancelled":
            fo().action_cancel(reason=reason or "Raised twice by mistake")
        st["expenses"][key] = exp
        return exp

    def _gen_expenses(self, st):
        st["expenses"] = {}
        who = st["grants"]["who"]
        coldchain = st["activities"]["coldchain"]
        mch = st["projects"]["mch1"]
        E = self._expense
        # --- EXP-2026-0001: the training case, 15,000 to ColdChain Logistics Ltd, Posted
        E(st, "coldchain", "who", "Vaccines & Medical Supplies", 15000, "posted", "vaccines",
          days_ago=30, partner="coldchain",
          extra={"project_id": mch.id, "activity_id": coldchain.id})
        # --- one standard expense per remaining state
        E(st, "draft", "who", "Administration", 450, "draft", "admin", partner="stationery")
        E(st, "submitted", "who", "Training", 2100, "submitted", "training", partner="conference")
        E(st, "approved", "who", "Field Travel", 1200, "approved", "travel", partner="fuel")
        E(st, "cancelled", "who", "Administration", 900, "cancelled", "admin", partner="stationery")
        E(st, "rejected", "who", "Training", 1800, "rejected", "training", partner="conference")
        self._gen_operating_expenses(st)

    # --------------------------------------------------- operating expenses
    def _gen_operating_expenses(self, st):
        Expense = self.env["arcs.expense"]
        if "is_operating" not in Expense._fields:
            st["trainer_actions"].append((
                "Operating Expenses",
                "Module arcs_expense_operating is not installed, so no operating expenses were created."))
            return
        today = st["today"]
        mgr_emp = st["emp"]["finance_officer"]
        period = {"period_from": today - timedelta(days=30), "period_to": today - timedelta(days=1)}
        # key, type suffix, line, account, amount-or-(qty, rate, persons), supplier, final state
        specs = [
            ("salaries", "salaries", "Salaries", "salaries", (None, None, None, 8000), None, "posted"),
            ("communication", "communication", "Administration", "admin", (None, None, None, 250), "stationery", "draft"),
            ("office", "office_running", "Administration", "admin", (None, None, None, 600), "stationery", "submitted"),
            ("repair", "small_repairing", "Administration", "admin", (None, None, None, 350), "stationery", "approved"),
            ("heating", "winter_heating", "Administration", "admin", (500, 0.9, None, None), "fuel", "posted"),
            ("transport", "transport", "Field Travel", "travel", (4, 50, None, None), "fuel", "posted"),
            ("stationery", "stationery", "Administration", "admin", (40, 5, None, None), "stationery", "posted"),
            ("fuel", "fuel", "Field Travel", "travel", (100, 2.2, None, None), "fuel", "posted"),
            ("perdiem", "per_diem", "Training", "training", (5, 12, 5, None), None, "posted"),
            ("accommodation", "accommodation", "Training", "training", (3, 40, 2, None), "hotel", "submitted"),
            ("hall", "hall_fee", "Training", "training", (2, 150, None, None), "conference", "cancelled"),
        ]
        for key, tsuffix, line, account, (qty, rate, persons, flat), supplier, final in specs:
            etype = self.env.ref("arcs_expense_type.expense_type_%s" % tsuffix)
            amount = flat if flat is not None else qty * rate * (persons or 1)
            extra = {
                "is_operating": True, "expense_type_id": etype.id,
                "requested_by": st["emp"]["amina"].id,
                "description": "%s - %s" % (etype.name, today.strftime("%B %Y")),
                "region_id": st["zones"]["central"].id,
                "program_id": st["programs"]["mch"].id, "project_id": st["projects"]["mch1"].id,
            }
            if etype.show_period:
                extra.update(period)
            if etype.show_quantity_rate:
                extra.update({"quantity": qty, "unit_rate": rate})
            if etype.show_persons:
                extra["persons"] = persons or 1
            self._expense(st, "op_" + key, "who", line, amount, final, account,
                          days_ago=3, partner=supplier if etype.show_supplier else None, extra=extra)
