{
    "name": "ARCS Donor Mgmt - Closure",
    "version": "17.0.1.0.5",
    "summary": "Project/grant closeout with verification and returned-fund computation.",
    "category": "Accounting/ARCS Donor Management",
    "license": "LGPL-3", "author": "ARCS",
    "depends": ["arcs_report"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "views/arcs_closure_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
}
