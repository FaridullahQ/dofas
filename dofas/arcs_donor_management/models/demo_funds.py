"""Demo area 8: fund receipts (Draft/Posted) and donor supplementary funding requests."""
from datetime import timedelta

from odoo import models


class ArcsDemoFunds(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _receipt(self, st, key, gkey, amount, installment, days_ago, post=True, voucher=True, extra=None):
        env = self._as(st, "finance_officer")
        grant = st["grants"][gkey]
        vals = {
            "grant_id": grant.id, "amount": amount, "installment": installment,
            "received_date": st["today"] - timedelta(days=days_ago),
            "journal_id": st["jrn"]["bank"].id,
            "receivable_account_id": st["acc"]["donor_source"].id,
            "amount_percentage": amount / grant.approved_amount,
            "purpose": "Funds for %s" % grant.name,
        }
        if voucher:
            vals["bank_voucher_ref"] = "BV-%s" % key.upper()
        vals.update(extra or {})
        rec = env["arcs.fund.receipt"].create(vals)
        self._tag("receipt_" + key, rec)
        rec.action_refresh_program_allocation()
        if post:
            self._attach(rec, "Bank voucher %s.pdf" % rec.name)
            rec.action_post()
        st["receipts"][key] = rec
        return rec

    def _gen_funds(self, st):
        st["receipts"] = {}
        # WHO: Tranche 1 = 100,000 (40%) posted; Tranche 2 left as a Draft
        self._receipt(st, "who_t1", "who", 100000, "Tranche 1", 60)
        self._receipt(st, "who_t2", "who", 75000, "Tranche 2", 0, post=False, voucher=False)
        # cash received on the other Active grants (not reimbursement/revolving: those are
        # funded through claims and cycles, see the funding-model section)
        self._receipt(st, "unicef", "unicef", 60000, "Tranche 1", 55)
        self._receipt(st, "echo", "echo", 40000, "Tranche 1", 50)
        self._receipt(st, "sida", "sida", 30000, "Tranche 1", 50)
        self._receipt(st, "danida", "danida", 20000, "Tranche 1", 50)
        self._receipt(st, "adf", "adf", 50000, "Single payment", 45)

        # --- donor supplementary funding requests: every state, WHO grant
        FR = lambda: self._as(st, "finance_officer", "arcs.donor.funding.request")
        st["funding_requests"] = {}

        def make(key, amount, reason, ref, upto):
            req = FR().create({"grant_id": st["grants"]["who"].id, "amount_requested": amount,
                               "reason": reason, "reference": ref})
            self._tag("funding_req_" + key, req)
            if upto in ("requested", "approved", "rejected"):
                self._attach(req, "Justification %s.pdf" % ref)
                req.action_request()
            if upto == "approved":
                req.write({"amount_approved": amount - 500,
                           "decision_note": "Donor confirmed a slightly lower amount (bank fees)."})
                req.action_donor_approve()
            elif upto == "rejected":
                req.write({"decision_note": "Donor has no further funds this quarter."})
                req.action_donor_reject(reason="Donor has no further funds this quarter")
            elif upto == "cancelled":
                req.action_cancel(reason="No longer needed")
            st["funding_requests"][key] = req
            return req

        make("draft", 10000, "Cover higher cold-chain transport costs", "FR-2026-001", "draft")
        make("requested", 15000, "Extra vaccines for the new district", "FR-2026-002", "requested")
        make("approved", 20000, "Supplementary funding for outreach", "FR-2026-003", "approved")
        make("rejected", 12000, "Additional training budget", "FR-2026-004", "rejected")
        make("cancelled", 8000, "Duplicate request", "FR-2026-005", "cancelled")
