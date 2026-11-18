/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useState, onWillStart } from "@odoo/owl";

// Order here drives both the progress dots and the Previous/Next sequence.
// Each id has a matching sub-template named arcs_about.Slide<PascalId>,
// selected in the main template below - add a new slide by adding one
// entry here and one matching t-call block in the XML.
const SLIDES = [
    { id: "welcome", title: "Welcome" },
    { id: "flow", title: "How The System Works" },
    { id: "roles", title: "Roles In DoFAS" },
    { id: "core_terms", title: "Core Financial Terms" },
    { id: "four_form", title: "Acquisition (Four-Form) - Step By Step" },
    { id: "acquisition_terms", title: "Acquisition & Budget Control Terms" },
    { id: "cash_terms", title: "Cash & Spending Terms" },
    { id: "structure_terms", title: "Organisational Structure" },
    { id: "donor_terms", title: "Donor & Funding Terms" },
    { id: "governance_terms", title: "Governance, Compliance & Closure" },
];

export class ArcsUserGuide extends Component {
    setup() {
        this.orm = useService("orm");
        this.slides = SLIDES;
        this.state = useState({
            index: 0,
            company: {
                company_id: false, company_name: "", company_email: "",
                company_phone: "", company_website: "", company_address: "",
                suite_version: "",
            },
        });
        onWillStart(async () => {
            this.state.company = await this.orm.call("arcs.about", "get_company_info", []);
        });
    }

    get currentSlide() { return this.slides[this.state.index]; }
    get isFirst() { return this.state.index === 0; }
    get isLast() { return this.state.index === this.slides.length - 1; }

    next() { if (!this.isLast) { this.state.index++; } }
    prev() { if (!this.isFirst) { this.state.index--; } }
    goTo(i) { this.state.index = i; }

    onKeydown(ev) {
        if (ev.key === "ArrowRight") { this.next(); }
        else if (ev.key === "ArrowLeft") { this.prev(); }
    }
}
ArcsUserGuide.template = "arcs_about.UserGuide";

registry.category("actions").add("arcs_about.user_guide", ArcsUserGuide);
