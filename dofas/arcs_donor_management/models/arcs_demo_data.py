"""DoFAS demo data engine.

One abstract model, ``arcs.demo.data``, drives the whole demo load/unload.
The scenario code itself lives in one file per area (``demo_*.py``), each of
which extends this model with ``_gen_<area>`` methods. ``_STEPS`` below fixes
the order in which they run.

Design rules (see the scenario map approved by the user):

* Everything loads or nothing does: ``_generate`` runs inside the caller's
  transaction and any failure is raised as a UserError naming the section, so
  the transaction (including the Settings switch itself) rolls back. There is
  no silent skipping.
* Records are created by calling the real button methods (``action_*``) as the
  user who owns that role, so states, vouchers and the audit log are genuine.
  The role user is combined with ``su`` so that ACL/record-rule gaps never mask
  a business error; role checks (``has_group``) still see the real role.
* Every record created, directly or as a side effect of a button, is tagged in
  ``ir.model.data`` under the module ``__arcs_demo__`` - this is what unload
  uses, so only demo records are ever removed.
* Dates are relative to the day of loading.
"""
import base64
import json
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DEMO_MODULE = "__arcs_demo__"
DEMO_PASSWORD = "Training@2026"
PARAM_PREV = "arcs_demo.company_settings_set"   # company fields the demo filled
PARAM_PREV_DONORS = "arcs_demo.noop"

# Models whose new rows (whatever created them) are tagged after the load, so
# that records produced as side effects of buttons are removed on unload too.
TRACKED_MODELS = [
    "arcs.donor", "arcs.grant", "arcs.budget", "arcs.budget.line",
    "arcs.budget.transfer", "arcs.commitment", "arcs.program", "arcs.project",
    "arcs.project.component", "arcs.activity", "arcs.fund.receipt",
    "arcs.fund.receipt.allocation", "arcs.donor.funding.request",
    "arcs.expense", "arcs.spend.request", "arcs.spend.request.line",
    "arcs.advance", "arcs.advance.liquidation", "arcs.asset", "arcs.zone",
    "arcs.compliance.checklist", "arcs.compliance.checklist.line",
    "arcs.compliance.verification", "arcs.grant.agreement",
    "arcs.grant.release.schedule.line", "arcs.donor.report",
    "arcs.department.report", "arcs.project.closure",
    "arcs.revolving.cycle", "arcs.revolving.cycle.line",
    "arcs.reimbursement.claim", "arcs.multi.donor.project",
    "arcs.multi.donor.project.member", "arcs.multi.donor.shared.cost",
    "arcs.multi.donor.shared.cost.line",
    "account.move", "hr.department", "hr.employee", "res.partner",
    "res.users", "account.analytic.account", "ir.attachment",
    "product.product", "product.template", "product.category", "stock.location",
    "stock.picking", "stock.move", "stock.move.line",
    "stock.quant", "stock.lot",
    "account.account", "account.journal", "account.analytic.plan",
    "arcs.audit.log",
]

# Run order. Each name is a method defined in one of the demo_*.py files.
_STEPS = [
    ("Setup: accounts, journals, company settings", "_gen_setup"),
    ("People: regions, departments, employees, 9 role users", "_gen_people"),
    ("Donors", "_gen_donors"),
    ("Grants (all states)", "_gen_grants"),
    ("Budgets and budget transfers", "_gen_budgets"),
    ("Program / Project / Activity", "_gen_programs"),
    ("Fund receipts and donor funding requests", "_gen_funds"),
    ("Expenses (standard and operating)", "_gen_expenses"),
    ("Acquisition requests", "_gen_acquisitions"),
    ("Advances and liquidations", "_gen_advances"),
    ("Assets", "_gen_assets"),
    ("Funding models (earmarked, multi-donor, reimbursement, revolving, ...)", "_gen_funding_models"),
    ("Compliance and grant governance", "_gen_compliance"),
    ("Reports", "_gen_reports"),
    ("Closure", "_gen_closure"),
]


class ArcsDemoData(models.AbstractModel):
    _name = "arcs.demo.data"
    _description = "DOFAS Demo Data Generator"

    # ------------------------------------------------------------------ utils
    def _xmlid(self, key):
        return "%s.%s" % (DEMO_MODULE, key)

    def _tag(self, key, record):
        """Tag ``record`` as demo data under a stable key."""
        self.env["ir.model.data"].sudo().create({
            "name": key, "module": DEMO_MODULE, "model": record._name,
            "res_id": record.id, "noupdate": True,
        })
        return record

    def _ref(self, key):
        rec = self.env.ref(self._xmlid(key), raise_if_not_found=False)
        return rec

    def _as(self, st, role, model=None):
        """Environment (or model) acting as the demo user of ``role``."""
        user = st["users"][role]
        env = self.env(user=user.id, su=True,
                       context=dict(self.env.context, allowed_company_ids=[st["company"].id]))
        return env[model] if model else env

    def _attach(self, record, name="Supporting document.pdf"):
        """A real attachment on ``record`` - several gates demand one."""
        return self.env["ir.attachment"].sudo().create({
            "name": name, "datas": base64.b64encode(b"DoFAS demo document"),
            "res_model": record._name, "res_id": record.id,
            "mimetype": "application/pdf",
        })

    def _expect_block(self, st, func, label):
        """Run ``func`` expecting a UserError; remember it as a trainer action
        (a refusal that leaves no record). If it does NOT raise, that is a
        scenario failure and is raised."""
        try:
            with self.env.cr.savepoint():
                func()
        except UserError as exc:
            st["trainer_actions"].append((label, exc.args[0] if exc.args else str(exc)))
            return
        raise UserError(_("Demo scenario error: '%s' was expected to be refused but succeeded.") % label)

    # ============================================================== generate
    def _generate(self, company):
        self = self.sudo().with_company(company)
        today = fields.Date.context_today(self)
        st = {"company": company, "today": today, "users": {}, "trainer_actions": []}

        if self.env.ref(self._xmlid("marker"), raise_if_not_found=False):
            raise UserError(_("Demo data is already loaded. Switch it off first."))

        before = self._snapshot_ids()
        for label, method in _STEPS:
            _logger.info("Demo data: section '%s' ...", label)
            try:
                getattr(self, method)(st)
            except Exception as exc:
                _logger.exception("Demo data: section '%s' failed", label)
                msg = exc.args[0] if isinstance(exc, UserError) and exc.args else repr(exc)
                raise UserError(_(
                    "Demo data could not be loaded and nothing was saved.\n\n"
                    "Section: %(section)s\nProblem: %(msg)s",
                    section=label, msg=msg)) from exc
        self._tag_side_effects(before)
        marker = self.env["res.partner"].sudo().create({
            "name": "DoFAS Demo Data marker", "active": False})
        self._tag("marker", marker)
        self.env["ir.config_parameter"].sudo().set_param(
            "arcs_demo.trainer_actions", json.dumps(st["trainer_actions"]))
        _logger.info("Demo data: loaded. Trainer actions recorded: %d", len(st["trainer_actions"]))
        return True

    def _snapshot_ids(self):
        snap = {}
        for model in TRACKED_MODELS:
            if model in self.env:
                self.env.cr.execute('SELECT COALESCE(MAX(id), 0) FROM "%s"' % self.env[model]._table)
                snap[model] = self.env.cr.fetchone()[0]
        return snap

    def _tag_side_effects(self, before):
        """Tag every row created during the load that is not tagged yet."""
        IMD = self.env["ir.model.data"].sudo()
        for model, max_id in before.items():
            Model = self.env[model].sudo().with_context(active_test=False)
            new = Model.search([("id", ">", max_id)])
            if not new:
                continue
            tagged = set(IMD.search([("module", "=", DEMO_MODULE), ("model", "=", model),
                                     ("res_id", "in", new.ids)]).mapped("res_id"))
            for rec in new:
                if rec.id not in tagged:
                    self._tag("auto_%s_%d" % (model.replace(".", "_"), rec.id), rec)

    # ================================================================= clear
    def _clear(self):
        """Remove demo records only, newest first, retrying until stable."""
        self = self.sudo()
        IMD = self.env["ir.model.data"].sudo()
        # 1. company settings the demo filled in must be unset first
        self._restore_company_settings()
        # 2. audit lines of demo records (immutable for users, removable by su)
        entries = IMD.search([("module", "=", DEMO_MODULE)], order="id desc")
        refs = ["%s,%s" % (e.model, e.res_id) for e in entries if e.model.startswith("arcs.")]
        if refs and "arcs.audit.log" in self.env:
            self.env.cr.execute(
                "DELETE FROM arcs_audit_log WHERE res_ref = ANY(%s)", (refs,))
        # 2b. finished stock movements cannot be deleted through the ORM by design
        self._purge_stock(entries)
        entries = IMD.search([("module", "=", DEMO_MODULE)], order="id desc")
        # 3. retry loop over tagged records, newest first
        pending = [(e.model, e.res_id) for e in entries if e.name != "marker"]
        stall = 0
        last = None
        while pending:
            failed = []
            for model, res_id in pending:
                if model not in self.env:
                    continue
                rec = self.env[model].with_context(active_test=False).browse(res_id).exists()
                if not rec:
                    continue
                try:
                    with self.env.cr.savepoint():
                        self._unlink_one(rec)
                except Exception as exc:  # noqa: BLE001 - retried below, raised if it never works
                    failed.append((model, res_id, exc))
            if not failed:
                break
            if last is not None and len(failed) >= last:
                stall += 1
            else:
                stall = 0
            last = len(failed)
            if stall >= 2:
                lines = ["%s #%s: %s" % (m, i, (e.args[0] if e.args else e)) for m, i, e in failed[:10]]
                raise UserError(_(
                    "Demo data could not be fully removed (%(n)s records are still "
                    "blocked):\n%(lines)s", n=len(failed), lines="\n".join(lines)))
            pending = [(m, i) for m, i, _e in failed]
        # 4. leftover tags (records removed by cascade) and the marker
        marker = self._ref("marker")
        if marker:
            marker.sudo().with_context(active_test=False).unlink()
        IMD.search([("module", "=", DEMO_MODULE)]).unlink()
        self.env["ir.config_parameter"].sudo().set_param("arcs_demo.trainer_actions", False)
        return True

    def _purge_stock(self, entries):
        """Done stock moves, their lines, valuation layers and quants are protected
        against deletion by Odoo. They only exist because the demo assets were received
        into stock, so the tagged ones are removed with SQL (demo rows only)."""
        ids = {}
        for e in entries:
            if e.model.startswith("stock."):
                ids.setdefault(e.model, []).append(e.res_id)
        if not ids:
            return
        cr = self.env.cr
        moves = ids.get("stock.move", [])
        products = [e.res_id for e in entries if e.model == "product.product"]
        cr.execute("SELECT to_regclass('stock_valuation_layer')")
        if cr.fetchone()[0]:   # only when stock_account is installed
            cr.execute("DELETE FROM stock_valuation_layer WHERE id = ANY(%s) OR stock_move_id = ANY(%s) "
                       "OR product_id = ANY(%s)", (ids.get("stock.valuation.layer", []), moves, products))
        cr.execute("DELETE FROM stock_move_line WHERE id = ANY(%s) OR move_id = ANY(%s)",
                   (ids.get("stock.move.line", []), moves))
        cr.execute("DELETE FROM stock_move WHERE id = ANY(%s)", (moves,))
        cr.execute("DELETE FROM stock_quant WHERE id = ANY(%s) OR product_id = ANY(%s)",
                   (ids.get("stock.quant", []), products))
        cr.execute("DELETE FROM stock_picking WHERE id = ANY(%s)", (ids.get("stock.picking", []),))
        self.env.invalidate_all()

    def _unlink_one(self, rec):
        """Unlink with the per-model preparation each model needs."""
        model = rec._name
        if model == "account.move":
            if rec.state == "posted":
                rec.button_draft()
            rec.with_context(force_delete=True).unlink()
            return
        if model == "arcs.fund.receipt" and rec.move_id:
            rec.move_id = False
        rec.unlink()

    def _restore_company_settings(self):
        param = self.env["ir.config_parameter"].sudo()
        raw = param.get_param(PARAM_PREV)
        if raw:
            for cid, fnames in json.loads(raw).items():
                company = self.env["res.company"].browse(int(cid)).exists()
                if company:
                    # only fields that were empty before the demo and that it filled
                    vals = {f: (False if f in company._fields else None) for f in fnames
                            if f in company._fields}
                    if vals:
                        company.write(vals)
        param.set_param(PARAM_PREV, False)
