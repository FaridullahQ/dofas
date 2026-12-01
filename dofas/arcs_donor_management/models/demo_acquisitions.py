"""Demo area 10: Acquisition Requests (the Four-Form flow), every state, with
the blocked 'Insufficient Funds' cases and their recovery records."""
import base64
from datetime import timedelta

from odoo import models


class ArcsDemoAcquisitions(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _acq(self, st, key, gkey, line, items, upto, activity=None, vendor="coldchain",
             reason=None, quote_total=None):
        """Create an acquisition and walk it with the real buttons.

        ``upto``: draft | submitted | committed | approved | insufficient |
        expense (approved and converted to a posted expense) | rejected | cancelled
        """
        amina = st["emp"]["amina"]
        dept = amina.department_id
        budget_line = self._line(st, gkey, line)
        vals = {
            "name": False, "requested_by": amina.id, "department_id": dept.id,
            "zone_id": dept.zone_id.id, "region_id": dept.zone_id.parent_id.id,
            "department_manager_id": dept.manager_id.id,
            "budget_holder_id": dept.zone_id.budget_holder_ids[:1].id,
            "budget_line_id": budget_line.id, "date_request": st["today"] - timedelta(days=10),
            "line_ids": [(0, 0, {"name": n, "quantity": q, "unit_estimate": p}) for n, q, p in items],
            "note": "Demo acquisition: %s" % key,
        }
        if activity:
            act = st["activities"][activity]
            vals.update({"activity_id": act.id, "project_id": act.project_id.id,
                         "program_id": act.project_id.program_id.id})
        req = self._as(st, "dept_manager", "arcs.spend.request").create(vals)
        self._tag("acq_" + key, req)
        holder = lambda: self._as(st, "dept_manager", "arcs.spend.request").browse(req.id)
        fm = lambda: self._as(st, "finance_manager", "arcs.spend.request").browse(req.id)
        ed = lambda: self._as(st, "executive_director", "arcs.spend.request").browse(req.id)

        if upto == "cancelled":
            holder().action_cancel(reason=reason or "Duplicate request")
            st["acq"][key] = req
            return req
        if upto == "draft":
            st["acq"][key] = req
            return req
        # Submit by the budget holder. When the activity is short the real button only
        # opens a warning; Finance then uses 'Submit anyway' (force submit).
        res = holder().action_submit()
        if req.state == "draft":
            fm().action_force_submit_ignore_activity()
        if upto == "submitted":
            st["acq"][key] = req
            return req
        if upto == "rejected":
            fm().action_reject(reason=reason or "Not in line with the approved plan")
            st["acq"][key] = req
            return req
        # Confirm Real Price (quotation wizard: vendor, reference, attachment)
        wiz_env = self._as(st, "finance_manager", "arcs.spend.request.quotation.wizard")
        att = self.env["ir.attachment"].sudo().create({
            "name": "Quotation %s.pdf" % key, "datas": base64.b64encode(b"DoFAS demo quotation"),
            "mimetype": "application/pdf"})
        wiz = wiz_env.with_context(default_request_id=req.id).create({
            "request_id": req.id, "vendor_id": st["vendors"][vendor].id,
            "quotation_ref": "QTN-2026-%s" % key.upper()[:8], "attachment_ids": [(6, 0, att.ids)],
            "line_ids": [(0, 0, {"request_line_id": l.id, "quoted_unit_price": l.unit_estimate})
                         for l in req.line_ids]})
        wiz.action_confirm()
        fm().action_commit()
        if upto == "insufficient":
            st["acq"][key] = req
            return req
        if upto == "committed":
            st["acq"][key] = req
            return req
        ed().action_approve()
        if upto == "expense":
            self._acq_expense(st, key, req)
        st["acq"][key] = req
        return req

    def _acq_expense(self, st, key, req):
        """Convert an approved acquisition to a posted expense (adopts its reserve)."""
        exp = self._as(st, "finance_officer", "arcs.expense").create({
            "request_id": req.id, "grant_id": req.grant_id.id, "budget_line_id": req.budget_line_id.id,
            "amount": req.approved_amount, "date": st["today"] - timedelta(days=7),
            "account_id": req.budget_line_id.account_ids[:1].id, "partner_id": req.vendor_id.id,
            "zone_id": req.zone_id.id, "department_id": req.department_id.id,
            "project_id": req.project_id.id, "activity_id": req.activity_id.id})
        self._tag("expense_acq_" + key, exp)
        self._attach(exp, "Invoice %s.pdf" % req.name)
        e_fo = self._as(st, "finance_officer", "arcs.expense").browse(exp.id)
        e_fm = self._as(st, "finance_manager", "arcs.expense").browse(exp.id)
        e_fo.action_submit()
        e_fm.action_approve()
        e_fm.action_post()
        st["expenses"]["acq_" + key] = exp

    def _gen_acquisitions(self, st):
        st["acq"] = {}
        A = self._acq
        A(st, "draft", "who", "Administration", [("Office laptop", 1, 1500)], "draft")
        A(st, "submitted", "who", "Administration", [("Printer and scanner", 1, 1800)], "submitted")
        A(st, "committed", "who", "Vaccines & Medical Supplies", [("Vaccine carriers", 100, 60)], "committed")
        # the training case: 5 solar refrigerators = 21,000, approved, converted to a posted expense
        A(st, "refrigerators", "who", "Vaccines & Medical Supplies",
          [("Solar-powered vaccine refrigerator", 5, 4200)], "expense", activity="coldchain")
        A(st, "approved", "who", "Training", [("Training materials", 40, 100)], "approved", vendor="stationery")
        A(st, "advance", "who", "Training", [("Venue and refreshments", 1, 5000)], "approved", vendor="conference")
        A(st, "rejected", "who", "Administration", [("Executive office chairs", 5, 500)], "rejected",
          vendor="stationery", reason="Not in the approved plan")
        A(st, "cancelled", "who", "Administration", [("Second printer order", 1, 1800)], "cancelled")
        # --- blocked on the Activity axis: 25,000 against 4,000 left on the activity
        A(st, "blocked_activity", "who", "Vaccines & Medical Supplies",
          [("Additional solar refrigerators", 5, 5000)], "insufficient", activity="coldchain")
        # --- blocked on the Budget Line axis, with its recovery records
        short = A(st, "blocked_line", "who", "Field Travel", [("Vehicle hire for field visits", 1, 30000)],
                  "insufficient", vendor="fuel")
        self._gen_acq_recovery(st, short)

    def _gen_acq_recovery(self, st, req):
        """Budget transfer and donor funding request raised from an Insufficient Funds
        acquisition, left in the Submitted / Requested state."""
        fm = self._as(st, "finance_manager", "arcs.spend.request").browse(req.id)
        fm.action_request_budget_transfer()
        transfer = req.budget_transfer_ids[-1:]
        self._tag("acq_transfer_blocked_line", transfer)
        transfer.write({"from_line_id": self._line(st, "who", "Salaries").id,
                        "reference": "MEMO-2026-110"})
        self._attach(transfer, "Shortfall memo.pdf")
        self._as(st, "finance_manager", "arcs.budget.transfer").browse(transfer.id).action_submit()
        fm.action_request_donor_funding()
        funding = req.donor_funding_ids[-1:]
        self._tag("acq_funding_blocked_line", funding)
        funding.write({"reference": "FR-2026-110"})
        self._attach(funding, "Shortfall justification.pdf")
        self._as(st, "finance_officer", "arcs.donor.funding.request").browse(funding.id).action_request()
