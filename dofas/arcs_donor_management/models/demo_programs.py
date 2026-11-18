"""Demo area 7: Program > Project > Activity tree, every state."""
from datetime import timedelta

from odoo import models


class ArcsDemoPrograms(models.AbstractModel):
    _inherit = "arcs.demo.data"

    def _program(self, st, key, code, name, gkey, line_name, cost, activate=True):
        env = self._as(st, "program_officer")
        line = self._line(st, gkey, line_name)
        prog = env["arcs.program"].create({
            "name": name, "code": code, "grant_id": st["grants"][gkey].id,
            "date_start": st["grants"][gkey].date_start, "date_end": st["grants"][gkey].date_end,
            "budget_line_id": line.id, "planned_cost": cost,
            "manager_id": st["users"]["program_officer"].id})
        self._tag("program_" + key, prog)
        if activate:
            prog.action_activate()
        st["programs"][key] = prog
        return prog

    def _project(self, st, key, code, name, prog, cost, activate=True):
        env = self._as(st, "project_manager")
        grant = prog.grant_id
        proj = env["arcs.project"].create({
            "name": name, "code": code, "program_id": prog.id, "grant_id": grant.id,
            "date_start": grant.date_start, "date_end": grant.date_end,
            "planned_cost": cost, "manager_id": st["users"]["project_manager"].id})
        self._tag("project_" + key, proj)
        if activate:
            proj.action_activate()
        st["projects"][key] = proj
        return proj

    def _activity(self, st, key, name, proj, cost, upto):
        """Walk an activity: draft, submit, approve, implement, close."""
        env = self._as(st, "program_officer")
        act = env["arcs.activity"].create({
            "name": name, "project_id": proj.id, "planned_cost": cost,
            "date_start": proj.date_start + timedelta(days=30),
            "date_end": proj.date_end - timedelta(days=30),
            "expected_outputs": "Delivered as planned", "expected_beneficiaries": 500})
        self._tag("activity_" + key, act)
        steps = ["submit", "approve", "implement", "close"]
        owner = {"submit": "program_officer", "approve": "project_manager",
                 "implement": "project_manager", "close": "project_manager"}
        for step in steps[:steps.index(upto) + 1] if upto else []:
            getattr(self._as(st, owner[step], "arcs.activity").browse(act.id), "action_" + step)()
        st["activities"][key] = act
        return act

    def _gen_programs(self, st):
        st["programs"], st["projects"], st["activities"] = {}, {}, {}
        # --- WHO training case: Program 90,000 > Project 60,000 > Activity 40,000
        prog = self._program(st, "mch", "MCH-2026", "Maternal & Child Health Program",
                             "who", "Vaccines & Medical Supplies", 90000)
        p1 = self._project(st, "mch1", "MCH-2026-001", "Immunization Outreach Project", prog, 60000)
        self._activity(st, "coldchain", "Cold Chain Equipment Distribution", p1, 40000, "implement")
        self._activity(st, "awareness", "Community Awareness Sessions", p1, 10000, None)          # Draft
        self._activity(st, "refresher", "Health Worker Refresher Training", p1, 5000, "submit")   # Submitted
        self._activity(st, "survey", "Baseline Survey", p1, 3000, "approve")                    # Approved
        self._activity(st, "workshop", "Needs Assessment Workshop", p1, 2000, "close")          # Closed
        self._project(st, "mch2", "MCH-2026-002", "Nutrition Outreach Project", prog, 20000, activate=False)  # Draft
        p3 = self._project(st, "mch3", "MCH-2026-003", "Pilot Vaccination Drive", prog, 10000)
        self._activity(st, "pilot", "Pilot Drive in Kabul", p3, 10000, "close")
        self._as(st, "project_manager", "arcs.project").browse(p3.id).action_close()          # Closed project
        # --- a Draft program (UNICEF)
        self._program(st, "school", "SCH-2026", "School Health Program", "unicef",
                      "School Health", 50000, activate=False)
        # --- a Closed program (ECHO): project + activity closed first, then the program
        wr = self._program(st, "winter", "WRL-2026", "Winter Relief Program", "echo",
                           "Winter Relief", 30000)
        wp = self._project(st, "winter1", "WRL-2026-001", "Winter Blanket Distribution", wr, 10000)
        self._activity(st, "blankets", "Blanket Distribution", wp, 10000, "close")
        self._as(st, "project_manager", "arcs.project").browse(wp.id).action_close()
        self._as(st, "program_officer", "arcs.program").browse(wr.id).action_close()
