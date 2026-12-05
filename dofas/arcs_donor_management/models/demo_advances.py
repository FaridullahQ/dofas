"""Demo area 11: cash advances (every state) and liquidations (every state)."""
import base64
from datetime import timedelta

from odoo import models


class ArcsDemoAdvances(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _partner_for(self, st, key, employee):
        """Debtor partner for an employee without an Odoo login."""
        partner = self.env["res.partner"].sudo().create({"name": employee.name})
        self._tag("partner_" + key, partner)
        return partner

    def _wiz_attachment(self, name):
        return self.env["ir.attachment"].sudo().create({
            "name": name, "datas": base64.b64encode(b"DoFAS demo document"),
            "mimetype": "application/pdf"})

    def _advance(self, st, key, gkey, line, amount, upto, employee=None, zone=None,
                 reason=None, advance=None):
        """upto: draft | locked | issued | cancelled"""
        Adv = self._as(st, "finance_manager", "arcs.advance")
        if advance is None:
            vals = {
                "grant_id": st["grants"][gkey].id, "budget_line_id": self._line(st, gkey, line).id,
                "amount": amount, "date": st["today"] - timedelta(days=15),
                "reference": "ADV-DEMO-%s" % key.upper(), "note": "Demo advance %s" % key,
            }
            if employee:
                emp = st["emp"][employee]
                vals.update({"advance_type": "employee", "employee_id": emp.id,
                             "partner_id": self._partner_for(st, "adv_" + key, emp).id})
            else:
                holder = st["users"]["project_manager"]
                vals.update({"advance_type": "zone", "zone_id": st["zones"][zone].id,
                             "holder_user_id": holder.id, "partner_id": holder.partner_id.id})
            advance = Adv.create(vals)
            self._tag("advance_" + key, advance)
        adv = Adv.browse(advance.id)
        if upto in ("locked", "issued", "cancelled"):
            adv.action_lock()
        if upto == "issued":
            self._disburse(st, adv)
        if upto == "cancelled":
            adv.action_cancel(reason=reason or "Trip cancelled")
        st["advances"][key] = advance
        return advance

    def _disburse(self, st, adv):
        wiz = self._as(st, "finance_manager", "arcs.advance.disbursement.wizard").with_context(
            default_advance_id=adv.id).create({
                "advance_id": adv.id, "journal_id": adv.grant_id.donor_id.bank_journal_ids[0].id,
                "reference": "DV-%s" % adv.name,
                "attachment_ids": [(6, 0, self._wiz_attachment("Disbursement voucher.pdf").ids)]})
        wiz.action_confirm()

    def _settle(self, st, adv, amount=None):
        wiz = self._as(st, "finance_manager", "arcs.advance.settlement.wizard").with_context(
            default_advance_id=adv.id).create({
                "advance_id": adv.id, "settlement_amount": amount or abs(adv.outstanding_amount),
                "journal_id": adv.grant_id.donor_id.bank_journal_ids[0].id, "reference": "DEP-%s" % adv.name,
                "attachment_ids": [(6, 0, self._wiz_attachment("Deposit slip.pdf").ids)]})
        wiz.action_confirm()

    def _liquidation(self, st, key, adv, expenses, upto, reason=None):
        """upto: draft | submitted | approved | posted | cancelled"""
        L = lambda r: self._as(st, "finance_manager", "arcs.advance.liquidation").browse(r.id)
        liq = self._as(st, "finance_manager", "arcs.advance.liquidation").create({
            "advance_id": adv.id, "expense_ids": [(6, 0, [e.id for e in expenses])],
            "date": st["today"] - timedelta(days=2), "note": "Demo liquidation %s" % key})
        self._tag("liquidation_" + key, liq)
        if upto in ("submitted", "approved", "posted"):
            L(liq).action_submit()
        if upto in ("approved", "posted"):
            self._as(st, "executive_director", "arcs.advance.liquidation").browse(liq.id).action_approve()
        if upto == "posted":
            L(liq).action_post()
        if upto == "cancelled":
            L(liq).action_cancel(reason=reason or "Wrong receipts attached")
        st["liquidations"][key] = liq
        return liq

    def _gen_advances(self, st):
        st["advances"], st["liquidations"] = {}, {}
        # --- Training case: Amina Yusuf, 5,000 for the training venue, from the approved acquisition
        req = st["acq"]["advance"]
        self._as(st, "finance_manager", "arcs.spend.request").browse(req.id).action_disburse_advance()
        adv = req.advance_id
        adv.sudo().write({"partner_id": self._partner_for(st, "adv_amina", st["emp"]["amina"]).id})
        self._tag("advance_amina", adv)
        st["advances"]["amina"] = adv
        self._advance(st, "amina", None, None, None, "issued", advance=adv)
        # she spent 3,500 at Kabul Conference Center (posted expense), liquidates, returns 1,500
        exp = self._expense(st, "adv_amina", "who", "Training", 3500, "posted", "training",
                            days_ago=8, partner="conference")
        self._liquidation(st, "amina", adv, [exp], "posted")
        self._settle(st, adv)                      # returns 1,500 -> advance auto-closes
        # --- a Draft zone advance, a Locked one, a Cancelled one (locked then cancelled)
        self._advance(st, "draft", "who", "Field Travel", 3000, "draft", zone="kabul")
        self._advance(st, "locked", "who", "Field Travel", 2500, "locked", zone="nangarhar")
        self._advance(st, "cancelled", "who", "Field Travel", 1000, "cancelled", zone="kabul",
                      reason="Field trip postponed")
        # --- Hamid Noori: Issued, still open, with a liquidation in every state
        adv = self._advance(st, "hamid", "who", "Field Travel", 2000, "issued", employee="hamid")
        small = {}
        for k, amount in [("draft", 100), ("submitted", 120), ("approved", 150),
                          ("posted", 200), ("cancelled", 80)]:
            small[k] = self._expense(st, "adv_hamid_" + k, "who", "Field Travel", amount, "posted",
                                     "travel", days_ago=6, partner="fuel")
            self._liquidation(st, "hamid_" + k, adv, [small[k]], k)
