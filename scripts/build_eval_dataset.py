"""Write the labelled evaluation dataset. Labels were assigned by reading the source documents."""
import json
from pathlib import Path

A24, A26 = "port-linden-air-permit-2024.pdf", "port-linden-air-permit-amendment-2026.pdf"
BW, CO = "brackwater-discharge-permit-2026.pdf", "brackwater-consent-order-2026.pdf"
TS, CV = "tessaly-battery-construction-permit-2026.pdf", "corvane-hazardous-waste-suspension-2026.pdf"
AR, RW, CR = "ardmore-cement-capacity-reduction-2026.pdf", "ridgeway-expansion-impact-assessment-2026.pdf", "port-linden-compliance-report-2025.docx"

items = []


def q(text, relevant, category=None, answerable=True):
    items.append({"id": f"q{len(items) + 1:02d}", "kind": "retrieval", "question": text, "category": category, "answerable": answerable,
                  "relevant": [{"document": d, "heading": h} for d, h in relevant]})


# Known signal categories: asked in analyst language, often without the permit's own vocabulary.
q("Which plants were allowed to make more product than before?", [(A26, "3.1 Production Capacity - Process Unit A"), (RW, "2.2 Capacity")], "CAPACITY_INCREASE")
q("Where is permitted output being cut back?", [(AR, "2.1 Clinker Production")], "CAPACITY_DECREASE")
q("Is anyone building a brand-new plant?", [(TS, "1.2 Site")], "NEW_FACILITY")
q("Which companies are entering a market for the first time?", [(TS, "1.1 Applicant")], "NEW_MARKET_PARTICIPANT")
q("Which operators had their authorization pulled?", [(CV, "3. Suspension")], "PERMIT_REVOKED")
q("What new products can facilities now make?", [(A26, "3.2 Product Changes")], "PRODUCT_SCOPE_CHANGE")
q("How have air pollution caps changed?", [(A26, "3.3 Emission Limits"), (AR, "2.2 Emission Limits")], "EMISSION_LIMIT_CHANGE")
q("Which wastewater limits got stricter?", [(BW, "2.1 Outfall 001")], "DISCHARGE_LIMIT_CHANGE")
q("Who has broken the terms of a permit?", [(CO, "2.1 Copper Exceedances"), (CO, "2.2 Late Submittal"), (CV, "2. Inspection Findings")], "COMPLIANCE_VIOLATION")
q("What fines have regulators imposed?", [(CO, "3.1 Civil Penalty"), (CO, "1. Parties")], "ENFORCEMENT_ACTION")
q("What new monitoring or reporting duties apply?", [(A26, "4.1 Monitoring"), (A26, "4.2 Reporting"), (BW, "3. Monitoring Requirements"), (BW, "4. Compliance Schedule")], "REGULATORY_OBLIGATION_CHANGE")
q("Which sites plan to add production lines?", [(RW, "2.1 Facility Expansion"), (RW, "1. Executive Summary")], "FACILITY_EXPANSION")
q("Which existing permits were modified?", [(A26, "1. Facility Overview"), (A26, "Air Quality Permit Amendment AQ-2217-01"), (AR, "Air Permit Modification AP-5102-M4")], "PERMIT_AMENDED")
# Free-form questions.
q("What is the daily maximum copper concentration allowed at Outfall 001?", [(BW, "2.1 Outfall 001")])
q("How many drums of spent solvent did inspectors find outside containment?", [(CV, "2. Inspection Findings")])
q("When must the continuous NOx monitor be installed on stack S-1?", [(A26, "4.1 Monitoring")])
q("How much polypropylene did Process Unit A actually produce in 2025?", [(CR, "2. Production")])
q("How much cathode active material will the calcination unit produce?", [(TS, "2.2 Process Unit 2 - Calcination")])
q("What happens if Tessaly does not start construction in time?", [(TS, "4. Conditions of Approval")])
q("Why was the Ardmore clinker limit lowered?", [(AR, "2.1 Clinker Production")])
q("How much additional cooling water would Ridgeway withdraw?", [(RW, "3.2 Water Resources")])
q("How long must Port Linden keep oxidizer temperature records?", [(A24, "4.1 Monitoring")])
# Unanswerable from this corpus.
q("What is the stock price of Tessaly Battery Materials?", [], answerable=False)
q("Who is the chief executive of Corvane Chemical?", [], answerable=False)
q("What are the tritium limits for nuclear power reactors?", [], answerable=False)
q("How many employees work at the Ardmore Cement Plant?", [], answerable=False)
q("What is the recipe for sourdough bread?", [], answerable=False)


def x(doc, *signals):
    items.append({"id": f"x{sum(i['kind'] == 'extraction' for i in items) + 1:02d}", "kind": "extraction", "document": doc,
                  "signals": [{"type": t, "pages": p, "fields": f} for t, p, f in signals]})


x(A24, ("PERMIT_ISSUED", [1], {}))
x(A26, ("CAPACITY_INCREASE", [2], {"previous_value": "85,000", "new_value": "120,000", "unit": "tons per year", "process_unit": "Process Unit A", "product": "polypropylene resin"}),
  ("PRODUCT_SCOPE_CHANGE", [2], {"process_unit": "Process Unit A", "product": "ethylene-propylene random copolymer"}),
  ("EMISSION_LIMIT_CHANGE", [2], {"previous_value": "42.0", "new_value": "38.5", "unit": "tons per year"}),
  ("EMISSION_LIMIT_CHANGE", [2], {"previous_value": "61.0", "new_value": "74.0", "unit": "tons per year"}),
  ("PERMIT_AMENDED", [1], {}), ("REGULATORY_OBLIGATION_CHANGE", [3], {"deadline": "2027-03-31"}))
x(BW, ("PERMIT_ISSUED", [1], {}), ("PERMIT_AMENDED", [1], {}),
  ("DISCHARGE_LIMIT_CHANGE", [1], {"previous_value": "1.3", "new_value": "0.9", "unit": "mg/L", "process_unit": "Outfall 001"}),
  ("DISCHARGE_LIMIT_CHANGE", [1], {"previous_value": "45", "new_value": "30", "unit": "mg/L", "process_unit": "Outfall 001"}),
  ("REGULATORY_OBLIGATION_CHANGE", [2], {"deadline": "2026-06-30"}))
x(CO, ("COMPLIANCE_VIOLATION", [1], {"process_unit": "Outfall 001"}), ("ENFORCEMENT_ACTION", [1, 2], {"new_value": "148,500", "unit": "USD"}),
  ("REGULATORY_OBLIGATION_CHANGE", [2], {"deadline": "2027-02-28"}))
x(TS, ("NEW_FACILITY", [1], {}), ("NEW_MARKET_PARTICIPANT", [1], {}), ("PERMIT_ISSUED", [1], {}))
x(CV, ("PERMIT_REVOKED", [1], {"effective_date": "2026-11-05"}), ("COMPLIANCE_VIOLATION", [1], {}), ("REGULATORY_OBLIGATION_CHANGE", [2], {"deadline": "2027-01-10"}))
x(AR, ("CAPACITY_DECREASE", [1], {"previous_value": "1,100,000", "new_value": "640,000", "unit": "tons per year"}),
  ("EMISSION_LIMIT_CHANGE", [1], {"previous_value": "890", "new_value": "510", "unit": "tons per year"}), ("PERMIT_AMENDED", [1], {}))
x(RW, ("FACILITY_EXPANSION", [1], {}), ("CAPACITY_INCREASE", [1], {"previous_value": "30,000", "new_value": "48,000", "unit": "tons per year"}),
  ("OTHER_RELEVANT_EVENT", [2], {"deadline": "2027-01-29"}))
x(CR)

out = Path(__file__).resolve().parents[1] / "data" / "evaluation_datasets" / "demo.json"
out.write_text(json.dumps({"name": "Demonstration corpus v1", "description": "27 questions (5 unanswerable) and 9 labelled documents over the synthetic corpus. "
    "The corpus and the extraction rules were written by the same author, so extraction scores are in-sample and do not estimate performance on real permits.",
    "items": items}, indent=1))
print(len(items), "items")
