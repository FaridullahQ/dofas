{
    "name": "ARCS Donor Mgmt - About & Help",
    "version": "17.0.2.0.0",
    "summary": "Help menu: an interactive slide-by-slide User Guide, FAQs, and Support Contact. Optional, enabled from ARCS Settings.",
    "description": "Adds a 'Help' menu with three pages: User Guide (an OWL slider covering company "
                   "details, the end-to-end process flow, every role, the Acquisition Four-Form "
                   "walkthrough, and a full glossary of the suite's terminology, navigable forward "
                   "and backward via buttons, dots, or the keyboard), FAQs (answers to common "
                   "questions), and Support Contact (how to reach the organisation directly). "
                   "The menu is shown only when enabled from ARCS Settings.",
    "category": "Accounting/ARCS Donor Management",
    "license": "LGPL-3",
    "author": "ARCS",
    "depends": ["arcs_base"],
    "data": [
        "security/arcs_about_groups.xml",
        "security/ir.model.access.csv",
        "views/arcs_about_action.xml",
        "views/arcs_faq_views.xml",
        "views/arcs_support_contact_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "arcs_about/static/src/scss/arcs_about_slider.scss",
            "arcs_about/static/src/js/arcs_about_slider.js",
            "arcs_about/static/src/xml/arcs_about_slider.xml",
        ],
    },
    "installable": True,
}
