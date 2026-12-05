"""Demo area 1-2: accounting set-up, company settings, regions, departments,
employees and the nine role users."""
import json

from odoo import _, models
from odoo.exceptions import UserError

from .arcs_demo_data import DEMO_PASSWORD, PARAM_PREV

# role key -> (group xmlid, display name, login)
ROLES = [
    ("donor_officer", "arcs_base.group_donor_officer", "Donor Officer", "donor.officer"),
    ("program_officer", "arcs_base.group_program_officer", "Program Officer", "program.officer"),
    ("dept_manager", "arcs_base.group_dept_manager", "Department Manager", "dept.manager"),
    ("finance_officer", "arcs_base.group_finance_officer", "Finance Officer", "finance.officer"),
    ("finance_manager", "arcs_base.group_finance_manager", "Finance Manager", "finance.manager"),
    ("compliance_officer", "arcs_base.group_compliance_officer", "Compliance Officer", "compliance.officer"),
    ("procurement_officer", "arcs_base.group_procurement_officer", "Procurement Officer", "procurement.officer"),
    ("project_manager", "arcs_base.group_project_manager", "Project Manager", "project.manager"),
    ("executive_director", "arcs_base.group_executive_director", "Executive Director", "executive.director"),
]
LOGIN_DOMAIN = "dofas.demo"
# budget category key -> (account code base, name): every donor gets its own copy of each
COST_ACCOUNTS = [
    ("salaries", "60010", "Salaries and Wages"),
    ("vaccines", "60020", "Vaccines and Medical Supplies"),
    ("training", "60030", "Training Costs"),
    ("travel", "60040", "Field Travel"),
    ("admin", "60050", "Administration"),
    ("operating", "60060", "Operating Costs"),
    ("equipment", "60070", "Equipment and Assets Purchased"),
]


class ArcsDemoSetup(models.AbstractModel):
    _inherit = "arcs.demo.data"

    # ------------------------------------------------------------- helpers
    def _account(self, st, key, code, name, account_type, **extra):
        Account = self.env["account.account"].sudo()
        acc = Account.search([("code", "=", code), ("company_id", "=", st["company"].id)], limit=1)
        if not acc:
            acc = self._tag("acc_" + key, Account.create(dict(
                code=code, name=name, account_type=account_type,
                company_id=st["company"].id, **extra)))
        st["acc"][key] = acc
        return acc

    def _journal(self, st, key, code, name, jtype, **extra):
        Journal = self.env["account.journal"].sudo()
        j = Journal.search([("code", "=", code), ("company_id", "=", st["company"].id)], limit=1)
        if not j:
            j = self._tag("jrn_" + key, Journal.create(dict(
                code=code, name=name, type=jtype, company_id=st["company"].id, **extra)))
        st["jrn"][key] = j
        return j

    def _set_company(self, st, vals):
        """Fill company settings only where they are still empty; remember
        which ones the demo filled so unload can empty them again."""
        company = st["company"]
        todo = {}
        for fname, value in vals.items():
            current = company[fname]
            if not current:
                todo[fname] = value.id if hasattr(value, "id") else value
        if todo:
            company.sudo().write(todo)
            param = self.env["ir.config_parameter"].sudo()
            raw = param.get_param(PARAM_PREV)
            data = json.loads(raw) if raw else {}
            data.setdefault(str(company.id), [])
            data[str(company.id)] = sorted(set(data[str(company.id)]) | set(todo))
            param.set_param(PARAM_PREV, json.dumps(data))

    # ---------------------------------------------------- per-donor accounting
    def _cost_acc(self, st, donor, key):
        """The cost account of ``donor`` for one budget category."""
        return st["cost"][(donor.id, key)]

    def _donor_accounting(self, st, donor, idx):
        """Give one donor its OWN journals, accounts and stock locations, as the
        real set-up works: nothing is shared between donors."""
        code = donor.code
        k = "%s_" % donor.code.lower().replace("-", "_")
        acc = lambda key, base, name, atype: self._account(  # noqa: E731
            st, k + key, "%s%d" % (base, idx), "%s - %s" % (name, code), atype)
        jrn = lambda key, jcode, name, jtype, **kw: self._journal(  # noqa: E731
            st, k + key, "%s%d" % (jcode, idx), "%s - %s" % (name, code), jtype, **kw)
        bank_acc = acc("bank", "10110", "Bank", "asset_cash")
        cost_accounts = self.env["account.account"]
        for ckey, cbase, cname in COST_ACCOUNTS:
            cacc = acc("cost_" + ckey, cbase, cname, "expense")
            st["cost"][(donor.id, ckey)] = cacc
            cost_accounts |= cacc
        vals = {
            "cost_account_ids": [(6, 0, cost_accounts.ids)],
            "bank_journal_ids": [(6, 0, [jrn("bank", "ABK", "Bank", "bank",
                                              default_account_id=bank_acc.id).id])],
            "receipt_account_id": acc("source", "10190", "Donor Funds Source", "asset_cash").id,
            "expense_journal_id": jrn("expense", "AEX", "Expenses", "general").id,
            "expense_clearing_account_id": acc("clearing", "21010", "Expense Clearing", "liability_current").id,
            "advance_book": True,
            "advance_journal_id": jrn("advance", "AAD", "Advances", "general").id,
            "advance_account_id": acc("adv_rec", "13010", "Staff Advances Receivable", "asset_current").id,
            "advance_payable_account_id": acc("adv_pay", "21020", "Advances Payable (Clearing)", "liability_current").id,
            "advance_cash_account_id": acc("adv_cash", "10120", "Advance Cash", "asset_cash").id,
            "advance_clearing_account_id": acc("adv_clr", "13020", "Advance Clearing", "asset_current").id,
            "asset_book_disposal": True,
            "asset_disposal_journal_id": jrn("disposal", "ADS", "Asset Disposal", "general").id,
            "asset_disposal_income_account_id": acc("disp_inc", "49010", "Disposal Proceeds", "income").id,
            "asset_disposal_loss_account_id": acc("disp_loss", "69010", "Disposal Write-off", "expense").id,
        }
        wh = self.env["stock.warehouse"].sudo().search([("company_id", "=", st["company"].id)], limit=1)
        if wh:
            Loc = self.env["stock.location"].sudo()
            company_id = st["company"].id
            store, custody = (
                self._tag("loc_%s%s" % (k, key), Loc.create({
                    "name": "%s - %s" % (label, code), "usage": "internal",
                    "location_id": wh.lot_stock_id.id, "company_id": company_id}))
                for key, label in (("store", "Store"), ("custody", "In Use"))
            )
            loss = self._tag("loc_%sloss" % k, Loc.create({
                "name": "Disposal - %s" % code, "usage": "inventory", "company_id": company_id}))
            category = self._tag("categ_%s" % k, self.env["product.category"].sudo().create(
                {"name": "Assets - %s" % code}))
            vals.update({
                "asset_warehouse_id": wh.id, "asset_custody_location_id": custody.id,
                "asset_store_location_id": store.id, "asset_disposal_location_id": loss.id,
                "asset_product_category_id": category.id,
            })
        donor.sudo().write(vals)

    # ----------------------------------------------------------------- setup
    def _gen_setup(self, st):
        company = st["company"]
        st["acc"], st["jrn"] = {}, {}
        if self.env["account.move"].sudo().search_count(
                [("state", "=", "posted"), ("company_id", "=", company.id)]):
            raise UserError(_(
                "This database already has posted accounting entries, so it looks like a real "
                "database. The demo data only creates accounts and journals automatically on a "
                "test/training database. Please configure the Expense Journal, Expense Clearing "
                "Account and Advance accounts in ARCS Settings first, then switch the demo on again."))

        # analytic plan
        plan = company.arcs_default_analytic_plan_id or self.env["account.analytic.plan"].sudo().search([], limit=1)
        if not plan:
            plan = self._tag("plan_grants", self.env["account.analytic.plan"].sudo().create({"name": "Grants"}))
        st["plan"] = plan

        st["cost"] = {}  # (donor id, category key) -> that donor's own cost account
        vals = {
            "arcs_default_analytic_plan_id": plan,
            "arcs_enforce_program_ceilings": True,
        }
        self._set_company(st, vals)

    # ---------------------------------------------------------------- people
    def _gen_people(self, st):
        company = st["company"]
        Zone = self.env["arcs.zone"].sudo()
        Dept = self.env["hr.department"].sudo()
        Emp = self.env["hr.employee"].sudo()
        Users = self.env["res.users"].sudo().with_context(no_reset_password=True)

        # regions / provinces
        hq = self._tag("zone_hq", Zone.create({"name": "Head Office Kabul", "code": "HQ-KBL", "kind": "hq"}))
        central = self._tag("zone_central", Zone.create(
            {"name": "Central Region", "code": "CTR", "kind": "zone", "parent_id": hq.id}))
        eastern = self._tag("zone_eastern", Zone.create(
            {"name": "Eastern Region", "code": "EST", "kind": "zone", "parent_id": hq.id}))
        kabul = self._tag("zone_kabul", Zone.create(
            {"name": "Kabul Province", "code": "KBL", "kind": "province", "parent_id": central.id}))
        nangarhar = self._tag("zone_nangarhar", Zone.create(
            {"name": "Nangarhar Province", "code": "NGR", "kind": "province", "parent_id": eastern.id}))
        st["zones"] = {"hq": hq, "central": central, "eastern": eastern, "kabul": kabul, "nangarhar": nangarhar}

        # users (one per role)
        group_asset = self.env.ref("arcs_asset.group_asset_manager")
        base_user = self.env.ref("base.group_user")
        for key, gxmlid, label, login in ROLES:
            groups = [(4, base_user.id), (4, self.env.ref(gxmlid).id)]
            if key in ("finance_manager", "procurement_officer"):
                # asset moves create stock moves; Odoo only lets a Stock Manager validate them
                groups.append((4, group_asset.id))
                groups.append((4, self.env.ref("stock.group_stock_manager").id))
            user = self._tag("user_" + key, Users.create({
                "name": "Demo %s" % label,
                "login": "%s@%s" % (login, LOGIN_DOMAIN),
                "email": "%s@%s" % (login, LOGIN_DOMAIN),
                "password": DEMO_PASSWORD,
                "company_id": company.id, "company_ids": [(6, 0, [company.id])],
                "groups_id": groups,
            }))
            st["users"][key] = user
        # province / region managers and budget holder
        kabul.write({"manager_id": st["users"]["project_manager"].id,
                     "budget_holder_ids": [(6, 0, st["users"]["dept_manager"].ids)]})
        nangarhar.write({"manager_id": st["users"]["project_manager"].id,
                         "budget_holder_ids": [(6, 0, st["users"]["dept_manager"].ids)]})

        # employees linked to the role users (code EMP-00xx)
        st["emp"] = {}
        for i, (key, _g, label, _l) in enumerate(ROLES, start=1):
            emp = self._tag("emp_" + key, Emp.create({
                "name": "Demo %s" % label, "employee_code": "DEMO-%02d" % i,
                "user_id": st["users"][key].id, "company_id": company.id,
                "work_email": st["users"][key].email}))
            st["emp"][key] = emp

        # departments (hr.department with ARCS province + code)
        depts = {}
        for key, name, code, zone, mgr in [
            ("health", "Health", "HEALTH", kabul, "dept_manager"),
            ("logistics", "Logistics", "LOGIS", kabul, "dept_manager"),
            ("finance", "Finance", "FIN", kabul, "finance_manager"),
            ("it", "Information Technology", "IT", nangarhar, "dept_manager"),
        ]:
            depts[key] = self._tag("dept_" + key, Dept.create({
                "name": name, "code": code, "zone_id": zone.id,
                "manager_id": st["emp"][mgr].id, "company_id": company.id}))
        st["depts"] = depts
        for key, dept in [("dept_manager", "health"), ("finance_officer", "finance"),
                          ("finance_manager", "finance")]:
            st["emp"][key].department_id = depts[dept].id

        # staff who get advances / request acquisitions
        for key, name, code, dept in [
            ("amina", "Amina Yusuf", "EMP-0001", "health"),
            ("hamid", "Hamid Noori", "EMP-0002", "logistics"),
            ("zarmina", "Zarmina Safi", "EMP-0003", "it"),
        ]:
            st["emp"][key] = self._tag("emp_" + key, Emp.create({
                "name": name, "employee_code": code, "department_id": depts[dept].id,
                "company_id": company.id}))

        # vendors
        Partner = self.env["res.partner"].sudo()
        st["vendors"] = {}
        for key, name in [("coldchain", "ColdChain Logistics Ltd"),
                          ("conference", "Kabul Conference Center"),
                          ("stationery", "Safi Stationery Supplies"),
                          ("fuel", "Noor Fuel Station"),
                          ("hotel", "Kabul Serena Guesthouse")]:
            st["vendors"][key] = self._tag("vendor_" + key, Partner.create(
                {"name": name, "company_type": "company", "supplier_rank": 1}))
