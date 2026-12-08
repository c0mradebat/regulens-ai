"""Generate the synthetic demonstration corpus in data/sample_documents.

Every company, facility, agency, state and permit number below is fictional, and every page
carries a SYNTHETIC banner so that the files cannot be mistaken for government records.
"""
import io
from pathlib import Path

import pymupdf
from docx import Document as Docx
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parents[1] / "data" / "sample_documents"
BANNER = "SYNTHETIC DEMONSTRATION DOCUMENT - NOT A GOVERNMENT RECORD"
BODY = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=14, spaceAfter=7)
H = {
    0: ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, leading=23, spaceAfter=10),
    1: ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=12, spaceAfter=6),
    2: ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=9, spaceAfter=4),
}
CELL = ParagraphStyle("c", fontName="Helvetica", fontSize=9, leading=11)
CELLB = ParagraphStyle("cb", fontName="Helvetica-Bold", fontSize=9, leading=11)


def T(*rows): return ("table", rows)


def render(blocks):
    buf = io.BytesIO()

    def deco(c, d):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawCentredString(LETTER[0] / 2, LETTER[1] - 0.45 * inch, BANNER)
        c.drawCentredString(LETTER[0] / 2, 0.45 * inch, f"Page {d.page}")
        c.restoreState()

    flow = []
    for b in blocks:
        if b == "pagebreak":
            flow.append(PageBreak())
        elif b[0] == "table":
            rows = [[Paragraph(str(c), CELLB if i == 0 else CELL) for c in r] for i, r in enumerate(b[1])]
            n = len(rows[0])
            t = Table(rows, colWidths=[6.5 * inch / n] * n)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            flow += [t, Spacer(1, 9)]
        elif isinstance(b[0], int):
            flow.append(Paragraph(b[1], H[b[0]]))
        else:
            flow.append(Paragraph(b[1], BODY))
    SimpleDocTemplate(buf, pagesize=LETTER, margins=inch, topMargin=0.9 * inch, bottomMargin=0.9 * inch).build(
        flow, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def p(s): return ("p", s)


def facts(**kw): return T(("Field", "Value"), *[(k.replace("_", " "), v) for k, v in kw.items()])


DOCS = {}

DOCS["port-linden-air-permit-2024.pdf"] = [
    (0, "Air Quality Operating Permit AQ-2217-00"),
    facts(Facility_Name="Port Linden Polymers Plant", Permittee="Halvorsen Materials Group, Inc.",
          Permit_Number="AQ-2217-00", Issuing_Agency="Calderon Department of Environmental Protection",
          Jurisdiction="State of Calderon", Document_Type="Air Quality Permit",
          Date_Issued="March 14, 2024", Effective_Date="April 1, 2024"),
    (1, "1. Facility Overview"),
    p("The Port Linden Polymers Plant manufactures polypropylene resin at a 64-acre site on the Linden River. The facility is operated by Halvorsen Materials Group, Inc."),
    p("The Calderon Department of Environmental Protection hereby issues Permit AQ-2217-00 to Halvorsen Materials Group, Inc. for operation of the sources described in this document."),
    (1, "2. Existing Operations"),
    (2, "2.1 Process Unit A - Polymerization Reactor"),
    p("Process Unit A polymerizes propylene in a gas-phase reactor. The permitted production capacity of Process Unit A is 85,000 tons per year of polypropylene resin, calculated as a rolling twelve-month total."),
    (2, "2.2 Process Unit B - Pelletizing and Storage"),
    p("Process Unit B extrudes, pelletizes and stores resin. Particulate matter from pellet handling is controlled by fabric filter FF-2."),
    "pagebreak",
    (1, "3. Emission Limits"),
    p("The permittee shall not exceed the facility-wide limits in the following table."),
    T(("Pollutant", "Limit", "Unit"), ("Nitrogen oxides (NOx)", "42.0", "tons per year"),
      ("Volatile organic compounds (VOC)", "61.0", "tons per year"), ("Particulate matter (PM10)", "12.5", "tons per year")),
    (1, "4. Permit Conditions"),
    (2, "4.1 Monitoring"),
    p("The permittee shall monitor the regenerative thermal oxidizer combustion chamber temperature continuously and shall maintain records for five years."),
    (2, "4.2 Reporting"),
    p("The permittee shall submit a semiannual monitoring report within 30 days of the end of each reporting period."),
    (2, "4.3 General Provisions"),
    p("Any failure to comply with a condition of this permit constitutes a violation and may be grounds for enforcement action or permit revocation."),
]

DOCS["port-linden-air-permit-amendment-2026.pdf"] = [
    (0, "Air Quality Permit Amendment AQ-2217-01"),
    facts(Facility_Name="Port Linden Polymers Plant", Permittee="Halvorsen Materials Group Inc",
          Permit_Number="AQ-2217-01", Amends_Permit="AQ-2217-00",
          Issuing_Agency="Calderon Department of Environmental Protection", Jurisdiction="State of Calderon",
          Document_Type="Permit Amendment", Date_Issued="September 22, 2026", Effective_Date="January 15, 2027"),
    (1, "1. Facility Overview"),
    p("The Port Linden Polymers Plant manufactures polypropylene resin. The facility is operated by Halvorsen Materials Group, Inc."),
    p("This action amends Air Quality Operating Permit AQ-2217-00, issued March 14, 2024."),
    (1, "2. Existing Operations"),
    (2, "2.1 Process Unit A - Polymerization Reactor"),
    p("Process Unit A currently operates one gas-phase reactor train with a supporting catalyst feed system."),
    (2, "2.2 Process Unit B - Pelletizing and Storage"),
    p("Process Unit B extrudes, pelletizes and stores resin. No changes to Process Unit B throughput are authorized by this amendment."),
    "pagebreak",
    (1, "3. Proposed Modification"),
    (2, "3.1 Production Capacity - Process Unit A"),
    p("The permitted production capacity of Process Unit A is increased from 85,000 tons per year to 120,000 tons per year of polypropylene resin. The increase is supported by a second catalyst feed train and an uprated cycle gas compressor."),
    (2, "3.2 Product Changes"),
    p("The permittee is authorized to begin production of ethylene-propylene random copolymer in Process Unit A. The prior permit limited Process Unit A to polypropylene homopolymer."),
    (2, "3.3 Emission Limits"),
    p("The facility-wide emission limits are revised as shown below."),
    T(("Pollutant", "Previous Limit", "Revised Limit", "Unit"), ("Nitrogen oxides (NOx)", "42.0", "38.5", "tons per year"),
      ("Volatile organic compounds (VOC)", "61.0", "74.0", "tons per year"),
      ("Particulate matter (PM10)", "12.5", "12.5", "tons per year")),
    "pagebreak",
    (1, "4. Regulatory Conditions"),
    (2, "4.1 Monitoring"),
    p("The permittee shall install a continuous emission monitoring system for nitrogen oxides on stack S-1 no later than March 31, 2027."),
    (2, "4.2 Reporting"),
    p("Monitoring reports shall now be submitted quarterly instead of semiannually, beginning with the first full calendar quarter after the effective date."),
    (2, "4.3 General Provisions"),
    p("Any failure to comply with a condition of this permit constitutes a violation and may be grounds for enforcement action or permit revocation."),
]

DOCS["brackwater-discharge-permit-2026.pdf"] = [
    (0, "Industrial Wastewater Discharge Permit WD-0481-R3"),
    facts(Facility_Name="Brackwater Coatings Works", Permittee="Halvorsen Materials Group, Inc.",
          Permit_Number="WD-0481-R3", Issuing_Agency="Westmark Water Quality Board",
          Jurisdiction="State of Westmark", Document_Type="Water Discharge Permit",
          Date_Issued="February 18, 2026", Effective_Date="April 1, 2026"),
    (1, "1. Facility Overview"),
    p("The Brackwater Coatings Works produces architectural and marine coatings and discharges treated process wastewater to Brackwater Creek through Outfall 001."),
    p("The Westmark Water Quality Board hereby issues this renewed permit, which replaces Permit WD-0481-R2 in its entirety."),
    (1, "2. Effluent Limitations"),
    (2, "2.1 Outfall 001"),
    p("The daily maximum total copper limit at Outfall 001 is reduced from 1.3 mg/L to 0.9 mg/L to protect aquatic life in Brackwater Creek."),
    T(("Parameter", "Prior Limit", "New Limit", "Unit"), ("Total suspended solids", "45", "30", "mg/L"),
      ("Total copper", "1.3", "0.9", "mg/L"), ("Oil and grease", "15", "15", "mg/L")),
    (2, "2.2 Outfall 002"),
    p("Outfall 002 discharges non-contact stormwater only. Limits for Outfall 002 are unchanged from the prior permit."),
    "pagebreak",
    (1, "3. Monitoring Requirements"),
    p("The permittee shall collect 24-hour composite samples at Outfall 001 weekly. The prior permit required monthly sampling."),
    (1, "4. Compliance Schedule"),
    p("The permittee shall submit a copper source-reduction plan to the Board no later than June 30, 2026."),
    p("The permittee shall complete installation of a tertiary filtration system no later than December 31, 2026."),
    (1, "5. Standard Conditions"),
    p("The Board may modify, suspend or revoke this permit for cause, including any violation of its terms."),
]

DOCS["brackwater-consent-order-2026.pdf"] = [
    (0, "Administrative Consent Order ENF-2026-118"),
    facts(Facility_Name="Brackwater Coatings Works", Respondent="Halvorsen Materials Group, Inc.",
          Permit_Number="WD-0481-R3", Issuing_Agency="Westmark Water Quality Board", Jurisdiction="State of Westmark",
          Document_Type="Enforcement Notice", Date_Issued="August 6, 2026", Effective_Date="August 20, 2026"),
    (1, "1. Parties"),
    p("This Administrative Consent Order is entered into by the Westmark Water Quality Board and Halvorsen Materials Group, Inc., operator of the Brackwater Coatings Works."),
    (1, "2. Findings of Violation"),
    (2, "2.1 Copper Exceedances"),
    p("Between April 9, 2026 and June 25, 2026, the facility exceeded the daily maximum total copper limit at Outfall 001 on seven occasions. The highest reported concentration was 2.1 mg/L against a limit of 0.9 mg/L."),
    (2, "2.2 Late Submittal"),
    p("The Respondent failed to submit the copper source-reduction plan by the June 30, 2026 deadline."),
    "pagebreak",
    (1, "3. Order"),
    (2, "3.1 Civil Penalty"),
    p("The Respondent shall pay a civil penalty of $148,500 within 30 days of the effective date of this Order."),
    (2, "3.2 Corrective Action"),
    p("The Respondent shall complete installation of the tertiary filtration system by February 28, 2027."),
    (1, "4. Reservation of Rights"),
    p("Nothing in this Order limits the authority of the Board to revoke the permit if further violations occur."),
]

DOCS["tessaly-battery-construction-permit-2026.pdf"] = [
    (0, "Permit to Construct PTC-7730"),
    facts(Facility_Name="Tessaly Cathode Materials Facility", Permittee="Tessaly Battery Materials LLC",
          Permit_Number="PTC-7730", Issuing_Agency="Calderon Department of Environmental Protection",
          Jurisdiction="State of Calderon", Document_Type="Facility Approval",
          Date_Issued="June 11, 2026", Effective_Date="July 1, 2026"),
    (1, "1. Project Description"),
    (2, "1.1 Applicant"),
    p("Tessaly Battery Materials LLC is a newly formed company that has not previously operated an industrial facility in the State of Calderon."),
    (2, "1.2 Site"),
    p("The applicant will construct a new facility, the Tessaly Cathode Materials Facility, on a 112-acre greenfield site in Orrin County."),
    (1, "2. Authorization"),
    p("The Calderon Department of Environmental Protection hereby issues Permit to Construct PTC-7730 for the sources described below."),
    (2, "2.1 Process Unit 1 - Precursor Synthesis"),
    p("Process Unit 1 will produce nickel-manganese-cobalt precursor at a maximum rate of 18,000 metric tons per year."),
    (2, "2.2 Process Unit 2 - Calcination"),
    p("Process Unit 2 will operate four roller-hearth kilns to produce 22,000 metric tons per year of cathode active material."),
    "pagebreak",
    (1, "3. Emission Limits"),
    T(("Pollutant", "Limit", "Unit"), ("Nickel compounds", "0.8", "tons per year"), ("Particulate matter (PM2.5)", "6.2", "tons per year")),
    (1, "4. Conditions of Approval"),
    p("Construction shall commence within 18 months of the date of issuance or this permit becomes invalid."),
    p("The permittee shall conduct initial performance testing within 180 days of startup."),
]

DOCS["corvane-hazardous-waste-suspension-2026.pdf"] = [
    (0, "Notice of Permit Suspension HW-3356"),
    facts(Facility_Name="Corvane Solvent Recovery Center", Permittee="Corvane Chemical Corporation",
          Permit_Number="HW-3356", Issuing_Agency="Tamarack Bureau of Waste Management",
          Jurisdiction="State of North Tamarack", Document_Type="Enforcement Notice",
          Date_Issued="October 29, 2026", Effective_Date="November 5, 2026"),
    (1, "1. Background"),
    p("Corvane Chemical Corporation operates the Corvane Solvent Recovery Center under Hazardous Waste Storage Permit HW-3356."),
    (1, "2. Inspection Findings"),
    p("On October 8, 2026, Bureau inspectors observed 214 drums of spent solvent stored outside the permitted containment area, in violation of Condition 7 of the permit."),
    p("The Respondent failed to maintain secondary containment for Tank T-9."),
    (1, "3. Suspension"),
    p("Hazardous Waste Storage Permit HW-3356 is hereby suspended, effective November 5, 2026, and the facility shall not accept additional hazardous waste until the suspension is lifted."),
    "pagebreak",
    (1, "4. Reinstatement Requirements"),
    p("The Respondent shall submit a corrective action plan no later than January 10, 2027."),
    p("The Bureau will schedule a reinspection within 45 days of receiving a complete plan."),
]

DOCS["ardmore-cement-capacity-reduction-2026.pdf"] = [
    (0, "Air Permit Modification AP-5102-M4"),
    facts(Facility_Name="Ardmore Cement Plant", Permittee="Ardmore Building Products Company", Permit_Number="AP-5102-M4",
          Issuing_Agency="Tamarack Air Resources Division", Jurisdiction="State of North Tamarack",
          Document_Type="Permit Amendment", Date_Issued="May 4, 2026", Effective_Date="June 1, 2026"),
    (1, "1. Facility Overview"),
    p("The Ardmore Cement Plant is a dry-process Portland cement plant operated by Ardmore Building Products Company."),
    (1, "2. Modification"),
    (2, "2.1 Clinker Production"),
    p("The permitted clinker production capacity is reduced from 1,100,000 tons per year to 640,000 tons per year following the permanent retirement of Kiln 2."),
    (2, "2.2 Emission Limits"),
    p("The sulfur dioxide limit for the plant is decreased from 890 tons per year to 510 tons per year."),
]

DOCS["ridgeway-expansion-impact-assessment-2026.pdf"] = [
    (0, "Draft Environmental Impact Assessment EIA-26-09"),
    facts(Facility_Name="Ridgeway Resins Complex", Applicant="Halvorsen Materials Group, Inc.",
          Document_Type="Environmental Impact Assessment", Issuing_Agency="Westmark Office of Environmental Review",
          Jurisdiction="State of Westmark", Publication_Date="November 12, 2026"),
    (1, "1. Executive Summary"),
    p("Halvorsen Materials Group, Inc. proposes an expansion of the Ridgeway Resins Complex that would add a third epoxy resin line. No approval has been granted, and this assessment is a draft issued for public comment."),
    (1, "2. Proposed Action"),
    (2, "2.1 Facility Expansion"),
    p("The proposed expansion would add a new production line, Line 3, within the existing 40-acre footprint."),
    (2, "2.2 Capacity"),
    p("If approved, epoxy resin production capacity would increase from 30,000 tons per year to 48,000 tons per year."),
    "pagebreak",
    (1, "3. Environmental Consequences"),
    (2, "3.1 Air Quality"),
    p("Modeled epichlorohydrin concentrations at the property boundary would remain below the state guideline value."),
    (2, "3.2 Water Resources"),
    p("The expansion would increase cooling water withdrawal from the Ridgeway Reservoir by approximately 0.4 million gallons per day."),
    (1, "4. Public Comment"),
    p("Written comments must be received by January 29, 2027."),
]

# A clean report: the vocabulary of violations appears, but only in negated form.
DOCX = [
    (0, "Annual Compliance Report 2025 - Port Linden Polymers Plant"),
    ("p", "SYNTHETIC DEMONSTRATION DOCUMENT - NOT A GOVERNMENT RECORD"),
    ("p", "Facility Name: Port Linden Polymers Plant"), ("p", "Permittee: Halvorsen Materials Group, Inc."),
    ("p", "Permit Number: AQ-2217-00"), ("p", "Issuing Agency: Calderon Department of Environmental Protection"),
    ("p", "Jurisdiction: State of Calderon"), ("p", "Document Type: Compliance Report"),
    ("p", "Publication Date: January 30, 2026"),
    (1, "1. Summary"),
    ("p", "During calendar year 2025 the facility operated in compliance with all conditions. No violations were recorded and no exceedances of any emission limit occurred."),
    (1, "2. Production"),
    ("p", "Process Unit A produced 79,410 tons of polypropylene resin against a permitted capacity of 85,000 tons per year."),
    (1, "3. Emissions Inventory"),
    (("table"), (("Pollutant", "Actual", "Limit", "Unit"), ("Nitrogen oxides (NOx)", "36.2", "42.0", "tons per year"),
                 ("Volatile organic compounds (VOC)", "55.9", "61.0", "tons per year"))),
    (1, "4. Certification"),
    ("p", "The responsible official certifies that the statements in this report are true, accurate and complete."),
]


def rasterize(pdf: bytes) -> bytes:
    """Turn a PDF into an image-only scan so that the OCR path is exercised."""
    src, out = pymupdf.open(stream=pdf, filetype="pdf"), pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=170)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, stream=pix.tobytes("jpeg"))
    return out.tobytes()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, blocks in DOCS.items():
        data = render(blocks)
        if name.startswith("ardmore"):
            data = rasterize(data)
        (OUT / name).write_bytes(data)
    d = Docx()
    for kind, val in DOCX:
        if kind == "table":
            t = d.add_table(rows=0, cols=len(val[0]))
            for r in val:
                cells = t.add_row().cells
                for c, v in zip(cells, r):
                    c.text = v
        elif isinstance(kind, int):
            d.add_heading(val, kind)
        else:
            d.add_paragraph(val)
    d.save(str(OUT / "port-linden-compliance-report-2025.docx"))
    print(f"Wrote {len(DOCS) + 1} documents to {OUT}")


if __name__ == "__main__":
    main()
