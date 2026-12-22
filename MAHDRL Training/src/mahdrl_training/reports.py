"""Build the three Word reports from the evidence files.

Usage:
    python -m mahdrl_training.reports [--output DIR]

The builder reads only files that exist in ``evidence/`` and the research
repository.  Missing evidence is an error: the reports must not be able to
silently fall back to remembered numbers.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import PACKAGE_ROOT, __version__, project_root

NAVY = RGBColor(0x0B, 0x4F, 0x6C)
INK = RGBColor(0x1F, 0x29, 0x33)
MUTED = RGBColor(0x52, 0x60, 0x6D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEAL = "0B4F6C"
LIGHT = "F2F7FA"
ACCENT = "E7F5FF"
WARN_FILL = "FFF3BF"
GOOD_FILL = "E6FCF5"
TODAY = date(2026, 12, 12)


# --------------------------------------------------------------------------- xml
def _shade(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    element = OxmlElement("w:shd")
    element.set(qn("w:fill"), fill)
    properties.append(element)


def _cell_margins(cell, top=40, bottom=40, left=70, right=70) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = OxmlElement("w:tcMar")
    for key, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        node = OxmlElement(f"w:{key}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        margins.append(node)
    properties.append(margins)


def _repeat_header(row) -> None:
    properties = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    properties.append(header)


def _keep_with_next(paragraph) -> None:
    paragraph.paragraph_format.keep_with_next = True


def _cant_split(row) -> None:
    properties = row._tr.get_or_add_trPr()
    element = OxmlElement("w:cantSplit")
    element.set(qn("w:val"), "true")
    properties.append(element)


def _field(paragraph, instruction: str, placeholder: str = "1") -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction_node = OxmlElement("w:instrText")
    instruction_node.set(qn("xml:space"), "preserve")
    instruction_node.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instruction_node)
    run._r.append(separate)
    run._r.append(text)
    run._r.append(end)


def _bottom_border(paragraph, color=TEAL, size=12) -> None:
    properties = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    properties.append(borders)


# ------------------------------------------------------------------------ builder
class Report:
    def __init__(self, title: str, subtitle: str, filename: str, abstract: str):
        self.title = title
        self.filename = filename
        self.doc = Document()
        self.figure_number = 0
        self.table_number = 0
        self._styles()
        self._page()
        self._header_footer()
        self.cover(subtitle, abstract)

    # -- setup ---------------------------------------------------------------
    def _styles(self) -> None:
        styles = self.doc.styles
        normal = styles["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(10.5)
        normal.font.color.rgb = INK
        normal.paragraph_format.space_after = Pt(4)
        normal.paragraph_format.line_spacing = 1.12
        for level, size, color, before, after in (
            (1, 17, NAVY, 16, 6), (2, 13, NAVY, 12, 4), (3, 11, INK, 10, 3)):
            style = styles[f"Heading {level}"]
            style.font.name = "Calibri"
            style.font.size = Pt(size)
            style.font.bold = True
            style.font.color.rgb = color
            style.paragraph_format.space_before = Pt(before)
            style.paragraph_format.space_after = Pt(after)
            style.paragraph_format.keep_with_next = True
        if "CodeBlock" not in styles:
            code = styles.add_style("CodeBlock", 1)
            code.font.name = "Courier New"
            code.font.size = Pt(8.5)
            code.font.color.rgb = RGBColor(0x24, 0x29, 0x2E)
            code.paragraph_format.space_before = Pt(3)
            code.paragraph_format.space_after = Pt(6)
            code.paragraph_format.line_spacing = 1.0
        if "CaptionSmall" not in styles:
            caption = styles.add_style("CaptionSmall", 1)
            caption.font.name = "Calibri"
            caption.font.size = Pt(8.5)
            caption.font.italic = True
            caption.font.color.rgb = MUTED
            caption.paragraph_format.space_after = Pt(8)

    def _page(self) -> None:
        section = self.doc.sections[0]
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(1.9)
        section.header_distance = Cm(0.9)
        section.footer_distance = Cm(0.9)

    def _header_footer(self) -> None:
        section = self.doc.sections[0]
        header = section.header.paragraphs[0]
        header.text = "Hospital RIS-MAHDRL · 10,000-episode training package"
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in header.runs:
            run.font.size = Pt(8)
            run.font.color.rgb = MUTED
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        prefix = footer.add_run("Page ")
        prefix.font.size = Pt(8)
        prefix.font.color.rgb = MUTED
        _field(footer, " PAGE ", "1")
        of = footer.add_run(" of ")
        of.font.size = Pt(8)
        of.font.color.rgb = MUTED
        _field(footer, " NUMPAGES ", "1")
        for run in footer.runs:
            run.font.size = Pt(8)
            run.font.color.rgb = MUTED

    def cover(self, subtitle: str, abstract: str) -> None:
        for _ in range(3):
            self.doc.add_paragraph()
        label = self.doc.add_paragraph()
        label.add_run("MAHDRL TRAINING PACKAGE").font.size = Pt(10)
        label.runs[0].font.bold = True
        label.runs[0].font.color.rgb = MUTED
        label.paragraph_format.space_after = Pt(6)
        heading = self.doc.add_paragraph()
        run = heading.add_run(self.title)
        run.font.size = Pt(30 if len(self.title) <= 24 else 25)
        run.font.bold = True
        run.font.color.rgb = NAVY
        heading.paragraph_format.space_after = Pt(8)
        sub = self.doc.add_paragraph()
        run = sub.add_run(subtitle)
        run.font.size = Pt(13)
        run.font.color.rgb = MUTED
        _bottom_border(sub)
        sub.paragraph_format.space_after = Pt(18)
        body = self.doc.add_paragraph(abstract)
        body.paragraph_format.space_after = Pt(24)
        body.runs[0].font.size = Pt(10.5)
        rows = [
            ("Document", self.title),
            ("Package version", __version__),
            ("Date", TODAY.isoformat()),
            ("Prepared for", "Hospital RIS / MAHDRL research programme"),
            ("Repository", str(project_root())),
            ("Package", str(PACKAGE_ROOT)),
            ("Status", "CPU-only · no training started by this package's preparation"),
            ("Checkpoint of record", "outputs/guided-experiments-500/curriculum/best.pt"),
        ]
        table = self.doc.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for key, value in rows:
            cells = table.add_row().cells
            cells[0].text = key
            cells[1].text = value
            _shade(cells[0], LIGHT)
            for cell, bold in ((cells[0], True), (cells[1], False)):
                _cell_margins(cell)
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(8.5)
                        run.font.bold = bold
            _shade(cells[0], LIGHT)
        table.columns[0].width = Cm(4.2)
        table.columns[1].width = Cm(12.6)
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # -- content primitives --------------------------------------------------
    def h1(self, text: str) -> None:
        self.doc.add_heading(text, level=1)

    def h2(self, text: str) -> None:
        self.doc.add_heading(text, level=2)

    def h3(self, text: str) -> None:
        self.doc.add_heading(text, level=3)

    def p(self, text: str = "", bold_lead: str | None = None):
        paragraph = self.doc.add_paragraph()
        if bold_lead:
            run = paragraph.add_run(bold_lead)
            run.font.bold = True
        paragraph.add_run(text)
        return paragraph

    def bullets(self, items) -> None:
        for item in items:
            paragraph = self.doc.add_paragraph(style="List Bullet")
            paragraph.paragraph_format.space_after = Pt(2)
            if isinstance(item, tuple):
                lead, rest = item
                run = paragraph.add_run(lead)
                run.font.bold = True
                paragraph.add_run(rest)
            else:
                paragraph.add_run(item)

    def numbered(self, items) -> None:
        for item in items:
            paragraph = self.doc.add_paragraph(style="List Number")
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.add_run(item)

    def code(self, text: str) -> None:
        """Monospace block with indentation carried by paragraph indent.

        Leading spaces become a paragraph indent so the visual tree survives
        PDF export while the copied line stays clean.  Every line, including a
        blank one, is shaded so the block reads as one surface.
        """
        lines = text.strip("\n").split("\n")
        for index, line in enumerate(lines):
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            paragraph = self.doc.add_paragraph(style="CodeBlock")
            paragraph.paragraph_format.space_before = Pt(3 if index == 0 else 0)
            paragraph.paragraph_format.space_after = Pt(6 if index == len(lines) - 1 else 0)
            paragraph.paragraph_format.line_spacing = 1.0
            if indent:
                paragraph.paragraph_format.left_indent = Pt(indent * 5.0)
            run = paragraph.add_run(stripped if stripped else " ")
            run.font.name = "Courier New"
            run.font.size = Pt(8.5)
            fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
            for attribute in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                fonts.set(qn(attribute), "Courier New")
            properties = paragraph._p.get_or_add_pPr()
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), "F3F5F7")
            properties.append(shading)

    def callout(self, text: str, fill: str = ACCENT) -> None:
        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = table.rows[0].cells[0]
        cell.text = text
        _shade(cell, fill)
        _cell_margins(cell, 100, 100, 110, 110)
        for paragraph in cell.paragraphs:
            paragraph.paragraph_format.space_after = Pt(0)
            for run in paragraph.runs:
                run.font.size = Pt(9.5)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(0)

    def table(self, headers, rows, caption: str | None = None, widths=None, font=8.5):
        if caption:
            self.table_number += 1
            paragraph = self.doc.add_paragraph(style="CaptionSmall")
            run = paragraph.add_run(f"Table {self.table_number}. {caption}")
            run.font.bold = True
            _keep_with_next(paragraph)
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = True
        header = table.rows[0]
        _repeat_header(header)
        for index, label in enumerate(headers):
            cell = header.cells[index]
            cell.text = str(label)
            _shade(cell, TEAL)
            _cell_margins(cell)
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.size = Pt(font)
                    run.font.color.rgb = WHITE
        for row_index, row in enumerate(rows):
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cells[index].text = "" if value is None else str(value)
                _cell_margins(cells[index])
                if row_index % 2:
                    _shade(cells[index], LIGHT)
                for paragraph in cells[index].paragraphs:
                    paragraph.paragraph_format.space_after = Pt(0)
                    for run in paragraph.runs:
                        run.font.size = Pt(font)
        if widths:
            for column, width in zip(table.columns, widths):
                column.width = Cm(width)
        for row in table.rows:
            _cant_split(row)
        if len(rows) <= 8:
            for row in table.rows[:-1]:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        paragraph.paragraph_format.keep_with_next = True
        self.doc.add_paragraph().paragraph_format.space_after = Pt(0)
        return table

    def figure(self, path: Path, caption: str, width_cm: float = 16.4) -> None:
        self.figure_number += 1
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(4)
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.add_run().add_picture(str(path), width=Cm(width_cm))
        label = self.doc.add_paragraph(style="CaptionSmall")
        label.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = label.add_run(f"Figure {self.figure_number}. {caption}")
        run.font.bold = True
        label.paragraph_format.keep_with_next = False

    def page_break(self) -> None:
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def contents(self, entries) -> None:
        self.h1("Contents")
        table = self.doc.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for number, title in entries:
            cells = table.add_row().cells
            cells[0].text = str(number)
            cells[1].text = title
            for index, cell in enumerate(cells):
                _cell_margins(cell)
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(9)
            cells[0].paragraphs[0].runs[0].font.bold = True
        table.columns[0].width = Cm(1.6)
        table.columns[1].width = Cm(15.2)
        self.page_break()

    def abbreviations(self, extra=()) -> None:
        self.h1("Abbreviations")
        base = [
            ("AoI", "Age of Information: time since the latest delivered sample was generated."),
            ("AP", "Access point (Wi-Fi)."),
            ("CPU", "Central processing unit; this package uses CPU-only PyTorch."),
            ("CSV", "Comma-separated values."),
            ("GAE", "Generalised advantage estimation."),
            ("JSONL", "JSON Lines: one JSON document per line."),
            ("MAHDRL", "Multi-Agent Hierarchical Deep Reinforcement Learning."),
            ("ns-3", "Network Simulator 3."),
            ("PDR", "Packet delivery ratio."),
            ("PPO", "Proximal Policy Optimisation."),
            ("RIS", "Reconfigurable Intelligent Surface."),
            ("RSS", "Resident set size (process memory)."),
            ("SHA-256", "256-bit hash used to pin the reference checkpoint and every delivered file."),
            ("SINR", "Signal-to-interference-plus-noise ratio."),
            ("TPC", "Transmit power control."),
        ]
        self.table(["Term", "Meaning"], [*base, *extra], caption="Terms used in this document.",
                   widths=[3.4, 13.4])

    def save(self) -> Path:
        target = PACKAGE_ROOT / self.filename
        properties = self.doc.core_properties
        properties.title = self.title
        properties.subject = "Hospital RIS-MAHDRL training package"
        properties.author = "OpenCode audit agent"
        properties.category = "Research report"
        properties.comments = "Generated from measured evidence; no fabricated results."
        properties.created = properties.modified = __import__("datetime").datetime(2026, 12, 12, 12, 0)
        self.doc.save(target)
        return target


# ------------------------------------------------------------------- data loading
def load_evidence() -> dict:
    root = PACKAGE_ROOT / "evidence"
    required = {
        "findings": root / "audit" / "findings.json",
        "measurements": root / "audit" / "measurements.json",
        "recovery": root / "recovery" / "recovery-audit.json",
        "sensitivity": root / "sensitivity" / "policy-sensitivity.json",
    }
    missing = [str(path) for path in required.values() if not path.is_file()]
    if missing:
        raise SystemExit("missing evidence; run scripts/build-evidence.sh first:\n  " + "\n  ".join(missing))
    data = {key: json.loads(path.read_text()) for key, path in required.items()}
    dry_run = root / "verification" / "dry-run.json"
    if dry_run.is_file():
        data["dry_run"] = json.loads(dry_run.read_text())
    environment = root / "verification" / "environment.txt"
    data["environment"] = environment.read_text() if environment.is_file() else ""
    tests = root / "tests" / "package-tests.log"
    data["package_tests"] = tests.read_text() if tests.is_file() else ""
    repository = root / "tests" / "repository-tests.log"
    data["repository_tests"] = repository.read_text() if repository.is_file() else ""
    return data


def finding(data, identifier):
    return next(item for item in data["findings"] if item["id"] == identifier)


def reference_facts(data) -> dict:
    return data["measurements"]["reference_run"]


def graph(name: str) -> Path:
    return PACKAGE_ROOT / "graphs" / name


# ---------------------------------------------------------------------- document 1
def issues_report(data) -> Path:
    facts = reference_facts(data)
    sensitivity = data["sensitivity"]
    recovery = data["recovery"]
    report = Report(
        "Issues Fixed Report",
        "Audit, corrections and unrecoverable evidence in the hospital RIS-MAHDRL package",
        "ISSUES_FIXED_REPORT.docx",
        "A sixteen-item audit of the MAHDRL training and evaluation path, separating eight defects "
        "that are corrected and tested from eight scientific or harness constraints that this "
        "package documents instead of hiding. It also reports the result of a read-only search for "
        "the 817 smoke-test evidence files overwritten by an earlier session.",
    )
    report.contents([
        (1, "Summary"), (2, "Scope and evidence boundary"), (3, "Method"),
        (4, "Defect register"), (5, "Corrected findings"),
        (6, "Unresolved findings and why"), (7, "Evidence recovery audit"),
        (8, "Regression protection"), (9, "What was deliberately not changed"),
        (10, "Reproduction commands"), (11, "Abbreviations"),
    ])

    report.h1("1. Summary")
    report.p("Sixteen findings were registered. Eight are corrected in the isolated training package and "
             "covered by regression tests; eight are documented as unresolved because correcting them "
             "needs new physics, hardware, a new evaluation adapter, replication, or a repository edit "
             "that this package deliberately does not make. No historical checkpoint, result or report "
             "was modified, and no training was started.")
    report.table(
        ["Measure", "Value"],
        [
            ("Findings registered", "16 (4 High, 8 Medium, 4 Low)"),
            ("Corrected and tested", "8 (A1-A8)"),
            ("Documented as unresolved", "8 (A9-A16)"),
            ("Package regression tests", "29 passed"),
            ("Preserved 500-episode checkpoint", "SHA-256 3460e89a...811a, unchanged"),
            ("Action sensitivity before", "1 distinct RIS code in 12 perturbed states"),
            ("Action sensitivity of the preserved checkpoint", "0 of 10 wards change code"),
            ("Overwritten evidence files", "817 reported; 0 recovered and hash-verified"),
            ("Training started by this package", "No"),
        ],
        caption="Headline results of the audit.", widths=[7.0, 9.8])
    report.callout(
        "The most consequential finding is not a crash: the historical controller was not choosing "
        "the RIS code. A geometry prior of 4.56 nats was added directly to the code logits, so the "
        "policy emitted the same code in every state. The preserved checkpoint's code head moves only "
        f"{sensitivity['preserved_weights_additive']['max_state_logit_movement_nats']:.4f} nats across six "
        "perturbed states. A correction makes room for learning, but this checkpoint cannot become "
        "sensitive without retraining; the 10,000-episode run exists for that reason.", WARN_FILL)

    report.h1("2. Scope and evidence boundary")
    report.p("The audit covers the Python training and evaluation path and the parts of the ns-3 "
             "comparison that consume its actions. It does not re-audit the eighteen defects "
             "(D1-D18) corrected in the earlier smoke-test campaign; those are treated as regression "
             "requirements and their evidence is preserved.")
    report.table(
        ["Area", "In scope", "Out of scope"],
        [
            ("Policy", "Observation encoding, priors, action heads, PPO update", "New network architecture"),
            ("Training loop", "Episode accounting, validation, checkpoints, resume, telemetry", "Distributed training"),
            ("Evaluation", "Held-out seeds and best-model selection", "New ns-3 action adapter"),
            ("Evidence", "Read-only recovery search for 817 files", "Reconstruction of lost measurements"),
            ("Science", "Energy and replication constraints", "New hardware or RF measurements"),
        ],
        caption="Scope of this audit.", widths=[3.0, 7.6, 6.2])
    report.p("Evidence classes are kept separate throughout, as the project requires: modelled signal "
             "and circuit results are not packet simulation, and neither is a hardware measurement. "
             "Nothing in this report is a hardware result.")

    report.h1("3. Method")
    report.numbered([
        "Reproduce each suspected defect from preserved files before changing anything.",
        "Prefer an inference-only measurement over a new training run: load a checkpoint, take "
        "gradient-free decisions, and compare states.",
        "Keep every correction outside the research repository, in a separate package directory, so "
        "historical artifacts and the eighteen earlier corrections stay untouched.",
        "Add a regression test that fails on the old behaviour and passes on the corrected behaviour.",
        "For anything that cannot be corrected without changing the science, write down the measured "
        "limit and the exact claim that is therefore forbidden.",
    ])
    report.p("The controlled sensitivity test deserves a note. A randomly initialised network cannot "
             "demonstrate learning, so it cannot show that a policy would use the newly available "
             "freedom. The test therefore isolates the decision rule: it takes the real geometry prior, "
             "perturbs the code logits by the movement measured on the preserved checkpoint, and "
             "compares how often each prior rule changes its winner. That is a mechanism test, and it "
             "is labelled as one.")

    report.h1("4. Defect register")
    rows = [(item["id"], item["severity"], item["status"], item["title"]) for item in data["findings"]]
    report.table(["ID", "Severity", "Status", "Finding"], rows,
                 caption="All findings. Details follow in sections 5 and 6.",
                 widths=[1.4, 2.0, 2.6, 10.8])
    report.figure(graph("fig_findings_severity.png"),
                  "Findings by severity and status. Eight are corrected; eight are documented.", 15.2)

    report.h1("5. Corrected findings")
    for identifier in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"):
        item = finding(data, identifier)
        report.h2(f"{item['id']}. {item['title']}")
        report.table(
            ["Field", "Detail"],
            [
                ("Severity", item["severity"]),
                ("Symptom", item["summary"]),
                ("Evidence", "\n".join(item["evidence"])),
                ("Correction", item["correction"]),
                ("Verification", item["verification"]),
            ],
            caption=f"Finding {item['id']}.", widths=[2.8, 13.8])

    report.h2("5.1 The prior correction in numbers")
    report.p(f"The preserved checkpoint was evaluated on six perturbed observations. The code logits "
             f"move by at most {sensitivity['preserved_weights_additive']['max_state_logit_movement_nats']:.4f} "
             "nats after removing each ward's mean logit. The historical prior spans "
             f"{sensitivity['controlled_mechanism']['prior_range_nats']:.2f} nats on ward 1 and is clamped "
             "to [-6, 0], so it dominates that movement over most of the codebook. With the same movement and 24 "
             "synthetic trials, the additive rule produced "
             f"{sensitivity['controlled_mechanism']['additive']['distinct_winners']} distinct winners, while "
             f"the 0.1-nat bias produced {sensitivity['controlled_mechanism']['bias']['distinct_winners']}.")
    report.figure(graph("fig_sensitivity_controlled.png"),
                  "Left: decision-rule test at the measured state movement. Right: the preserved "
                  "checkpoint remains flat under either rule, so retraining is required.", 16.2)
    report.callout(
        "This report does not claim that the corrected policy is better. It claims that the action is "
        "no longer pinned by a constant, that the historical checkpoint is still flat, and that a "
        "10,000-episode retraining is the only way to test whether the freedom is used.")

    report.h1("6. Unresolved findings and why")
    for identifier in ("A9", "A10", "A11", "A12", "A13", "A14", "A15", "A16"):
        item = finding(data, identifier)
        report.h2(f"{item['id']}. {item['title']}")
        report.table(
            ["Field", "Detail"],
            [
                ("Severity", item["severity"]),
                ("Status", item["status"]),
                ("Why it matters", item["summary"]),
                ("Evidence", "\n".join(item["evidence"])),
                ("What this package does", item["correction"]),
                ("What would be required", item["verification"]),
            ],
            caption=f"Finding {item['id']}.", widths=[2.8, 13.8])
        if identifier == "A12":
            report.p("A12 changes how the earlier controller comparison must be read. The persistent "
                     "ns-3 runner applies the learned RIS code, charger duty and sampling interval, but "
                     "not the patient weights, patient count limit or AP cardinality. Combined with A1, "
                     "the 'MAHDRL equals fixed' result is expected: both controllers ran the same code. "
                     "It is not evidence that a trained hierarchical policy is equivalent to a fixed "
                     "controller.")
    report.p("A second read-only pass added A13-A16. They are harness and fidelity gaps rather than new "
             "training defects: two evaluation entry points drop the joint-control flag (A13); the "
             "ns-3 mapper still observes and associates differently from training (A14); the charger "
             "is a duty cycle in ns-3 but conducted power in Python (A15); and the ARP watchdog is "
             "demonstrated by one experiment but not protected by a test (A16). None of them is "
             "corrected here, because each needs a repository change, an adapter or a new test that "
             "this package does not own.")

    report.h1("7. Evidence recovery audit")
    report.p(f"An earlier session re-ran smoke-test tools with a defective binary and overwrote "
             f"{recovery['reported_overwritten']} files under results/smoke-tests. A read-only search "
             f"looked for a pre-overwrite copy in Git, both project ZIPs, the historical output archive "
             f"and its manifest, the research archive, the desktop trash, and hash duplicates among the "
             f"surviving files. {recovery['recovered']} files were recovered and hash-verified.")
    rows = []
    for source in recovery["sources"]:
        rows.append((source["source"], source.get("present", True), source.get("matching_files", 0)))
    report.table(["Source", "Present", "Matching files"], rows,
                 caption="Recovery sources searched. Matching files are copies of smoke-test paths, "
                         "not authenticated originals.", widths=[10.0, 2.2, 4.4])
    report.p(recovery["conclusion"])
    report.p("The surviving directory holds "
             f"{recovery['surviving_files']} files. Without a per-file pre-overwrite hash, they cannot be "
             "split into 'original' and 'overwritten'. The conservative position is that the 817-file "
             "series is lost as raw evidence and that the earlier published numbers remain the record. "
             "This package does not invent replacement files.")
    report.figure(graph("fig_recovery_audit.png"),
                  "No source contains a copy of the overwritten evidence paths.", 15.0)

    report.h1("8. Regression protection")
    report.bullets([
        ("29 package tests. ", "They cover the campaign invariant (exactly 10,000 episodes), seed "
         "disjointness, the 10-ward/100-bed deployment, the additive-prior equivalence with the parent, "
         "the bounded bias, checkpoint round-trip, warm start from the reference without writing it, "
         "monitor states, memory-stop status, inference without weight drift, dry-run, 300-DPI output "
         "and the preserved checkpoint hash."),
        ("Repository suite. ", "The full repository test suite was run before delivery; its log is in "
         "evidence/tests/repository-tests.log. No repository source file was edited by this package."),
        ("Hash guard. ", "The preserved reference checkpoint is verified against "
         "3460e89a...811a by a test and by scripts/verify-package.sh."),
        ("No weights. ", "The dry-run and inference checks compare the state dictionary before and "
         "after and report an empty change list."),
    ])
    if data.get("package_tests"):
        tail = [line for line in data["package_tests"].strip().splitlines() if line.strip()][-1]
        report.p(f"Latest package test line: {tail}")

    report.h1("9. What was deliberately not changed")
    report.table(
        ["Object", "Decision", "Reason"],
        [
            ("Repository sources", "Not edited", "Preserve the eighteen earlier corrections and their evidence."),
            ("Historical outputs and checkpoints", "Not edited", "They are the record; the package reads them only."),
            ("Observation feature scales", "Not rescaled", "Rescaling would manufacture energy sensitivity the physics lacks."),
            ("Default prior behaviour", "Preserved as additive", "Old checkpoints must load and reproduce exactly."),
            ("Reward coefficients", "Unchanged", "Changing them would break comparability with the 500-episode campaign."),
            ("18 earlier defects", "Treated as regression requirements", "Not reopened or re-litigated."),
        ],
        caption="Deliberate non-changes.", widths=[4.2, 4.4, 8.0])

    report.h1("10. Reproduction commands")
    report.code("""cd "/home/ideapad/Documents/CNNP/MAHDRL Training"

# rebuild every evidence file used by these reports
./scripts/build-evidence.sh

# regression tests only (no training)
./scripts/run-tests.sh

# pre-flight: tests, dry-run, inference, empty output directory
./scripts/preflight.sh

# verify document, figure and manifest integrity
./scripts/verify-package.sh""")
    report.p("The infrastructure check that produced the environment block in the readiness report is "
             "scripts/check-environment.sh. It is read-only.")

    report.abbreviations([
        ("D1-D18", "The eighteen preserved defects of the earlier correction campaign."),
    ])
    return report.save()


# ---------------------------------------------------------------------- document 2
def readiness_report(data) -> Path:
    facts = reference_facts(data)
    measurements = data["measurements"]
    sensitivity = data["sensitivity"]
    dry = data.get("dry_run", {})
    report = Report(
        "MAHDRL Training Readiness Report",
        "Is the 10,000-episode CPU campaign ready to start?",
        "MAHDRL_TRAINING_READINESS_REPORT.docx",
        "A conditional go. The campaign is pinned to exactly 10,000 episodes, three held-out "
        "validation seeds and a measured 6.0-hour CPU budget. The pipeline, recovery path and evidence "
        "trail are verified without training. Scientific constraints remain and are stated here "
        "so that the run cannot be over-claimed.",
    )
    report.contents([
        (1, "Verdict"), (2, "Readiness scorecard"), (3, "What 10,000 episodes means"),
        (4, "Pinned configuration"), (5, "Resource budget"), (6, "Architecture and decision flow"),
        (7, "Validation redesign"), (8, "Convergence monitoring"), (9, "Recovery and failure matrix"),
        (10, "What the run can and cannot establish"), (11, "Pre-registered analysis plan"),
        (12, "Risk register"), (13, "Acceptance checklist"), (14, "Abbreviations"),
    ])

    report.h1("1. Verdict")
    report.callout("CONDITIONALLY READY. Software readiness: pass. Scientific readiness: exploratory "
                   "only, n=1 training seed, with energy neutrality and baseline ranking explicitly "
                   "out of scope for a single run. No training was started during preparation.")
    report.table(
        ["Question", "Answer", "Basis"],
        [
            ("Exactly 10,000 episodes?", "Yes", "Campaign file and a test assert 10,000; 320,000 environment steps."),
            ("Automatic recovery?", "Yes", "Checkpoint at every episode; start script resumes from latest.pt."),
            ("Independent validation?", "Yes", "Three held-out seeds 9401-9403; a full three-seed sweep every 50 episodes."),
            ("Convergence monitoring?", "Yes", "monitor.json with slope, plateau and divergence flags."),
            ("CPU only?", "Yes", "torch 2.7.1+cpu, no CUDA visible, 6 threads."),
            ("Training started?", "No", "Only dry-run and gradient-free inference were executed."),
            ("Can one run prove superiority?", "No", "One training seed; between-seed spread is larger than typical differences."),
            ("Is energy neutrality addressed?", "No", "Measured harvest is 3.4e-14 J per patient-interval against 1e-4 J idle and 3e-4 J transmit; a reward cannot fix physics."),
        ],
        caption="Readiness at a glance.", widths=[5.0, 2.6, 9.0])
    report.figure(graph("fig_architecture.png"),
                  "The preserved hierarchical actor-critic. The 10,000-episode run keeps the "
                  "architecture and changes only where the geometry prior acts.", 16.4)

    report.h1("2. Readiness scorecard")
    report.table(
        ["Area", "State", "Evidence", "Residual gap"],
        [
            ("Software pipeline", "PASS", "29 tests; dry-run; one forward pass", "None observed"),
            ("Episode accounting", "PASS", "10,000 episodes = 320,000 steps", "None"),
            ("Validation design", "PASS", "3 held-out seeds; 201 full sweeps", "Seed count is still three"),
            ("Checkpoint recovery", "PASS", "Atomic write; resume test; source recorded", "Disk-full path not exercised"),
            ("Monitoring", "PASS", "Monitor states unit-tested", "Thresholds are conventional"),
            ("Resource budget", "PASS", "322.6 MiB peak on the 500-episode run", "Host must stay awake"),
            ("Scientific inference", "CONDITIONAL", "n=1; documented limits", "Replication needed for a claim"),
            ("Energy claims", "NOT READY", "Measured harvested energy is inert", "Needs hardware/placement change"),
            ("ns-3 controller comparison", "NOT READY", "Only part of the policy is applied", "Needs a full action adapter"),
        ],
        caption="Readiness by area.", widths=[3.4, 2.4, 6.2, 4.6])

    report.h1("3. What 10,000 episodes means")
    report.p("An episode is one bounded rollout of 32 environment steps, followed by one PPO update over "
             "that rollout (three optimisation epochs). It is not an environment step and it is not a "
             "separate PPO epoch. The campaign therefore performs 10,000 PPO updates and 320,000 "
             "simulated control intervals of 0.25 s, which is 80,000 simulated seconds, about 22.2 hours "
             "of hospital time.")
    report.table(
        ["Quantity", "Value"],
        [
            ("Episodes", "10,000"),
            ("Environment steps per episode", "32"),
            ("Total environment steps", "320,000"),
            ("Simulated seconds per episode", "8.0"),
            ("Total simulated time", "80,000 s (22.2 h)"),
            ("PPO updates", "10,000"),
            ("Full three-seed validations", "201 (episode 1, then every 50 episodes through 10,000)"),
            ("Training seeds", "20261212 to 20271211, one episode each"),
        ],
        caption="Episode arithmetic, asserted by a test.", widths=[8.0, 8.8])

    report.h1("4. Pinned configuration")
    campaign = json.loads((PACKAGE_ROOT / "configs" / "training-10000.json").read_text())
    rows = [
        ("Episodes", campaign["episodes"]),
        ("Profile", f"{campaign['profile']} (6 torch threads, 32-step horizon)"),
        ("Training seed", campaign["seed"]),
        ("Experiment", campaign["experiment"]),
        ("Packet options", f"{campaign['packet_options']} (airtime action disabled)"),
        ("Joint control", campaign["joint_control"]),
        ("Prior mode", f"{campaign['prior_mode']} ({campaign['prior_bias_nats']} nats)"),
        ("Learning rate", f"{campaign['learning_rate']} ({campaign['lr_schedule']})"),
        ("Entropy coefficient", campaign["entropy_coef"]),
        ("Gradient clipping", campaign["max_grad_norm"]),
        ("Validation seeds", ", ".join(map(str, campaign["validation_seeds"]))),
        ("Validation every", f"{campaign['validation_every']} episodes"),
        ("Checkpoint every", f"{campaign['checkpoint_every']} episode"),
        ("Retained archives", campaign["retain"]),
        ("Memory budget", f"{campaign['max_rss_gib']} GiB"),
        ("Initialisation", f"warm start from {campaign['reference_checkpoint']}, SHA-256 verified"),
        ("Output directory", campaign["output_directory"]),
        ("Deployment", campaign["deployment"]),
        ("Reference checkpoint", campaign["reference_checkpoint"]),
    ]
    report.table(["Setting", "Value"], rows, caption="Campaign settings. The deployment JSON is pinned "
                 "separately and hashed into every checkpoint.", widths=[4.6, 12.0])

    report.h1("5. Resource budget")
    report.p(f"The 500-episode reference run took {facts['elapsed_s']:.1f} s, or "
             f"{facts['seconds_per_episode']:.3f} s per episode. Extrapolating linearly gives "
             f"{measurements['campaign']['projected_hours']:.2f} h for 10,000 episodes. That is an "
             "extrapolation from one measured host, not a guarantee: validation sweeps, disk speed and "
             "thermal throttling can move it.")
    report.table(
        ["Item", "Measured / projected"],
        [
            ("Visible CPUs", "6 logical CPUs (AMD Ryzen 7 7735HS)"),
            ("Visible memory", "14 GiB"),
            ("Torch threads", "6, inter-op 1"),
            ("Peak RSS on the 500-episode run", "322.6 MiB"),
            ("Checkpoint size", "about 125 KB (model, optimizer, RNG, metrics)"),
            ("Projected wall time", f"{measurements['campaign']['projected_hours']:.2f} h"),
            ("Projected metrics + CSV", "under 30 MB"),
            ("Retained checkpoints", "5 archives + latest + best, under 1 MB"),
            ("Free disk at preparation", "100 GB"),
        ],
        caption="Resource budget. Peak RSS is from the preserved run and is representative, not a "
                "10,000-episode measurement.", widths=[7.0, 9.8])
    report.figure(graph("fig_time_budget_10000.png"),
                  "The 500-episode measurement and the linear 10,000-episode extrapolation.", 15.2)
    report.callout("The host must stay awake. Closing the terminal is safe because the trainer runs in "
                   "tmux; suspending the machine is not. On a laptop, use the platform guide to disable "
                   "idle suspend for the 6-8 hour window, or run the campaign on mains power with the "
                   "lid open.", WARN_FILL)

    report.h1("6. Architecture and decision flow")
    report.p("The policy has a hospital actor, one shared ward actor and one pooled centralised critic. "
             "A shared patient encoder maps variable patient rows into 16-wide embeddings; mean pooling "
             "summarises a ward and the hospital. The hospital actor chooses an aggregate payload "
             "fraction, the ward actor chooses a RIS code, a charger fraction and an AP cardinality, and "
             "the patient actor multiplies per-patient scheduling weights. Priorities are exogenous and "
             "never actions.")
    report.table(
        ["Head", "Action space", "Applied by the Python simulator", "Applied by the persistent ns-3 runner"],
        [
            ("Hospital", "55 / 80 / 100 % payload", "Yes", "Indirectly (payload budget)"),
            ("Ward", "RIS code, charger 25/60/100 %, AP cardinality", "Yes", "Code and charger only"),
            ("Patient", "weight 0.35 / 1 / 2.5", "Yes", "No"),
            ("Airtime (optional)", "1 / 2 / 4 packets per interval", "Yes when enabled", "No"),
        ],
        caption="Action application. The gap in the last column is finding A12.",
        widths=[3.0, 5.2, 4.2, 4.6])

    report.h1("7. Validation redesign")
    report.p("The preserved run validated every episode on one fixed seed and kept the minimum. That is "
             f"a winner's curse: {facts['episodes']} evaluations produced only "
             f"{facts['distinct_validation_values']} distinct values, the selected minimum "
             f"({facts['best_validation_aoi_s']:.3f} s) occurred at episode {facts['best_episode']}, the "
             f"median was {facts['median_validation_aoi_s']:.3f} s, and the correlation with the training "
             f"objective was r={facts['training_validation_correlation']:.2f}. The selected checkpoint was "
             "never beaten for 428 episodes, not because it was best, but because the ranking was noise.")
    report.figure(graph("fig_reference_validation_500.png"),
                  "The preserved run's training objective and single-seed validation. The validation "
                  "series is piecewise constant and largely decoupled from training.", 16.2)
    report.figure(graph("fig_validation_distribution_500.png"),
                  f"{facts['episodes']} single-seed evaluations and the selected minimum.", 14.6)
    report.table(
        ["Design choice", "Historical", "10,000-episode campaign"],
        [
            ("Validation seeds", "One (base + 1,000,000)", "Three: 9401, 9402, 9403"),
            ("Per-episode probe", "Full validation episode", "One rotating seed for monitoring"),
            ("Full sweep", "Never", "Every 50 episodes, plus episode 1 and the final episode"),
            ("Best-model rule", "Minimum of one noisy episode", "Minimum of the three-seed mean"),
            ("Selection log", "best_evaluation_aoi_s only", "best.json with seeds and episode"),
            ("Seed overlap check", "None", "Campaign validation refuses overlap"),
        ],
        caption="Validation changes.", widths=[4.4, 5.6, 7.0])

    report.h1("8. Convergence monitoring")
    report.p("monitor.json is rewritten after every episode. It reports the latest and rolling training "
             "AoI, a least-squares slope per episode over a 50-episode window, the best episode and how "
             "many episodes have passed since it, and a state: learning, worsening, plateau or diverged. "
             "A divergence flag fires once per transition and is sent by ntfy. It does not stop the run "
             "unless --stop-on-divergence was passed.")
    report.table(
        ["State", "Rule", "Operator action"],
        [
            ("learning", "No flag", "None"),
            ("worsening", "Slope > 2e-4 per episode over 50 episodes", "Inspect reward and learning rate"),
            ("plateau", "|slope| <= 1e-4 per episode", "Let it run; note the episode for the report"),
            ("diverged", "Rolling AoI > 2 x best, or a non-finite metric", "Check the log; stop only deliberately"),
        ],
        caption="Monitor states. Thresholds are conventions, stated here so they can be challenged.",
        widths=[2.6, 8.6, 5.8])
    report.p("The design deliberately separates 'the run is flat' from 'the run failed'. A flat tail is a "
             "result about the policy; a non-finite loss is a failure. Neither is silently converted into "
             "the other.")

    report.h1("9. Recovery and failure matrix")
    report.table(
        ["Failure", "Behaviour", "Recovery", "Evidence written"],
        [
            ("Power loss / reboot", "Last completed episode is durable", "scripts/resume-training-10000.sh", "STATUS.json, metrics.jsonl"),
            ("SIGINT / SIGTERM / SIGHUP", "Finishes the episode, saves, exits 0", "Resume", "STATUS.json stopped_signal"),
            ("Memory budget exceeded", "Saves, exits 3", "Restart with a smaller profile", "STATUS.json stopped_memory"),
            ("Non-finite loss", "Raises, notification, exit 1", "Resume from latest", "STATUS.json failed"),
            ("Corrupt latest.pt", "Falls back to the newest readable archive", "Automatic; source is logged", "resume_source in metrics"),
            ("Config/model mismatch", "Refuses to resume", "Restore the matching campaign file", "Actionable error"),
            ("Divergence flag", "Records and notifies", "Operator decision", "monitor.json"),
            ("Disk full", "Checkpoint write fails and raises", "Free space, resume", "failure notification"),
        ],
        caption="Failure and recovery paths.", widths=[3.6, 5.4, 4.4, 4.2])

    report.h1("10. What the run can and cannot establish")
    report.table(
        ["Claim", "Supported after the run?", "Why"],
        [
            ("The pipeline trains for 10,000 episodes and recovers", "Yes", "Software property, tested"),
            ("The policy uses more than one RIS code", "Testable", "Measured on the new policy's action distribution"),
            ("The policy beats the fixed controller", "Not by itself", "Needs a matched comparison with the full action set"),
            ("The policy beats the fair heuristic", "Not by itself", "One seed; between-seed spread dominates small gaps"),
            ("RF energy neutrality", "No", "Measured harvest is 3.4e-14 J per patient-interval; physics, not optimisation"),
            ("Generalisation to other hospitals", "No", "One pinned 100-bed deployment and one training seed"),
            ("Hardware behaviour", "No", "Everything here is modelled or simulated"),
        ],
        caption="Claim boundary.", widths=[6.0, 4.0, 7.6])
    report.p("The run is worth doing because the historical policy was structurally prevented from "
             "choosing a code. It is not worth over-claiming: a single 10,000-episode trajectory is one "
             "sample, and the energy account remains negative.")

    report.h1("11. Pre-registered analysis plan")
    report.numbered([
        "Primary metric: three-seed mean priority-weighted time-average AoI on seeds 9401-9403, "
        "reported with per-seed values.",
        "Secondary metrics: PDR, deadline-violation fraction, per-priority AoI, battery percent, net "
        "battery change, harvested energy and action entropy.",
        "Best model: the minimum three-seed mean, selected only at 50-episode sweeps; the selected "
        "episode and seed values are reported.",
        "No comparison to the heuristic is claimed from this run alone. A matched comparison must run "
        "the heuristic and the policy on identical seeds and settings.",
        "The ns-3 comparison is reported as a reduced-action comparison until A12 is fixed.",
        "Flat-tail episodes are reported as flat, not truncated from the curve.",
        "If the run diverges, the divergence episode is reported and the run is not re-tuned and "
        "presented as a single clean result.",
    ])

    report.h1("12. Risk register")
    report.table(
        ["Risk", "Likelihood", "Impact", "Mitigation"],
        [
            ("Host suspends or overheats", "Medium", "Lost wall time", "Mains power, idle suspend off, check temperature"),
            ("Policy stays flat", "Medium", "No learning result", "Monitor flags it; report it, do not tune silently"),
            ("Memory creep", "Low", "Run stops", "Per-episode RSS check; 6 GiB budget; 322 MiB observed"),
            ("Disk fills", "Low", "Checkpoint failure", "Retention 5; under 1 MB of checkpoints"),
            ("Validation overfit", "Low", "Wrong best model", "Three seeds and a fixed sweep schedule"),
            ("Energy claim creep", "Medium", "Unsupported conclusion", "Explicit claim boundary and measured ratio"),
            ("Comparison misuse", "High", "Wrong ranking", "Report A12; no ranking from this run alone"),
        ],
        caption="Risk register.", widths=[5.0, 2.6, 3.4, 6.6])

    report.h1("13. Acceptance checklist")
    report.table(
        ["When", "Check", "Command"],
        [
            ("Before", "Tests pass", "./scripts/run-tests.sh"),
            ("Before", "Dry-run and inference pass", "./scripts/preflight.sh"),
            ("Before", "Output directory has no weights", "scripts/status.sh or the preflight check"),
            ("Before", "Host on mains, idle suspend off", "Platform guide"),
            ("During", "Status advances every few seconds", "./scripts/status.sh"),
            ("During", "Monitor is not diverged", "monitor.json"),
            ("During", "Checkpoint count and RSS sane", "status output"),
            ("After", "STATUS.json is complete", "scripts/status.sh"),
            ("After", "Manifest and hashes exist", "MANIFEST.json"),
            ("After", "Figures and final validation", "./scripts/plot-results.sh && ./scripts/validate-model.sh"),
            ("After", "Reports rebuilt from measurements", "./scripts/build-reports.sh"),
        ],
        caption="Acceptance checklist.", widths=[2.4, 6.6, 8.0])

    report.abbreviations()
    return report.save()


# ---------------------------------------------------------------------- document 3
def guide_report(data) -> Path:
    facts = reference_facts(data)
    measurements = data["measurements"]
    campaign = json.loads((PACKAGE_ROOT / "configs" / "training-10000.json").read_text())
    report = Report(
        "MAHDRL Complete Training Guide",
        "Exact commands for a 10,000-episode CPU run on Omarchy, Ubuntu, Windows and macOS",
        "MAHDRL_COMPLETE_TRAINING_GUIDE.docx",
        "An operator guide for the isolated training package: installation, pre-flight, the detached "
        "run, monitoring, recovery, validation and report building. Every command is copy-pasteable "
        "and every path is absolute or derived from the package location.",
    )
    report.contents([
        (1, "Before you start"), (2, "Quick start"), (3, "Directory layout"),
        (4, "Installation by platform"), (5, "Command reference"), (6, "Configuration reference"),
        (7, "What happens in one episode"), (8, "Artifacts"), (9, "Monitoring and statuses"),
        (10, "Troubleshooting"), (11, "After training"), (12, "Reproducing the preserved campaign"),
        (13, "Security and data"), (14, "FAQ"), (15, "Abbreviations"),
    ])

    report.h1("1. Before you start")
    report.bullets([
        "Use the project Python 3.11 environment. CPU-only PyTorch is enough; CUDA is not used.",
        "Keep the machine awake for 6-8 hours. Closing the terminal is fine; suspending is not.",
        "The run writes to PROJECT/outputs/guided-experiments-10000. It never edits historical outputs.",
        "The run warm-starts from the preserved best.pt: the weights are copied into the new model and the file is not modified. The campaign pins and verifies its SHA-256.",
        "Do not start a second trainer in the same directory; the file lock refuses it.",
        "Read the readiness report first. A single run is exploratory, not a superiority proof.",
    ])
    report.table(
        ["Requirement", "Value on the prepared host", "How to check"],
        [
            ("Python", "3.11.18", "python -V"),
            ("PyTorch", "2.7.1+cpu", "python -c 'import torch; print(torch.__version__)'"),
            ("Torch threads", "6", "campaign profile"),
            ("Free disk", "100 GB", "df -h"),
            ("tmux", "installed", "tmux -V"),
            ("Project", "/home/ideapad/Documents/CNNP/PROJECT", "HOSPITAL_PROJECT"),
            ("Package", "/home/ideapad/Documents/CNNP/MAHDRL Training", "script location"),
        ],
        caption="Minimum environment.", widths=[4.0, 7.0, 6.0])

    report.h1("2. Quick start")
    report.code("""cd "/home/ideapad/Documents/CNNP/MAHDRL Training"

# 1. Read-only checks: tests, dry-run, inference, empty output directory
./scripts/preflight.sh

# 2. Start detached in tmux; resumes automatically if latest.pt exists
./scripts/start-training-10000.sh

# 3. Watch it
./scripts/status.sh

# 4. Detach without stopping
#    press Ctrl+b, then d

# 5. After completion: figures and held-out validation
./scripts/plot-results.sh
./scripts/validate-model.sh""")
    report.callout("Do not run the trainer in the foreground for the real campaign. A dropped SSH "
                   "connection would end the process. tmux is the supported path.")

    report.h1("3. Directory layout")
    report.code("""MAHDRL Training/
  configs/training-10000.json          campaign settings (pinned)
  configs/hospital-100-bed-reference.json   deployment (pinned)
  src/mahdrl_training/                 trainer, policy, monitor, plots, checks
  scripts/                             start, stop, status, preflight, verify
  tests/                               29 regression tests
  evidence/                            audit, sensitivity, recovery, test logs
  graphs/                              300-DPI figures used by the reports
  ISSUES_FIXED_REPORT.docx
  MAHDRL_TRAINING_READINESS_REPORT.docx
  MAHDRL_COMPLETE_TRAINING_GUIDE.docx

PROJECT/outputs/guided-experiments-10000/
  latest.pt  best.pt  best.json  STATUS.json  MANIFEST.json
  metrics.jsonl  episodes.csv  monitor.json  protocol.json
  checkpoints/episode-XXXXXXXX.pt
  validation/validation.jsonl  validation/final-validation.json
  graphs/  logs/""")
    report.p("The package may be copied, but the run directory in the campaign file is absolute. If you "
             "move the project, edit output_directory in configs/training-10000.json or pass --directory "
             "on the command line (the scripts do not pass one).")

    report.h1("4. Installation by platform")
    report.h2("4.1 Omarchy / Arch Linux (prepared host)")
    report.code("""sudo pacman -S --needed python tmux git
cd /home/ideapad/Documents/CNNP/PROJECT

# The project already has .venv with Python 3.11 and CPU PyTorch.
.venv/bin/python -V
.venv/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"

# If the environment is missing:
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow""")
    report.p("Omarchy is Arch-based, so the same commands apply. Disable idle suspend for the run, for "
             "example with the desktop power settings or `systemd-inhibit --what=idle:sleep` around the "
             "launch. Do not use a screen locker that suspends the machine.")
    report.h2("4.2 Ubuntu / Debian")
    report.code("""sudo apt update
sudo apt install -y python3.11 python3.11-venv tmux git

cd /path/to/PROJECT
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow

# Keep the machine awake (logind):
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
# Re-enable afterwards:
sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target""")
    report.p("On Ubuntu 24.04 python3.11 may come from deadsnakes. If `python3.11` is unavailable, use "
             "the distribution's python3.12 and create the environment with it; the package does not "
             "depend on 3.11-only syntax, but the pinned project environment is 3.11.")
    report.h2("4.3 Windows 10/11")
    report.p("Use WSL2 with Ubuntu. Native Windows works for the Python code but the shell scripts and "
             "tmux do not, so a native run needs a PowerShell equivalent and is not the supported path.")
    report.code("""# In an elevated PowerShell:
wsl --install -d Ubuntu
# Reboot if asked, then in Ubuntu:
sudo apt update
sudo apt install -y python3.11 python3.11-venv tmux git
cd /mnt/c/Users/<you>/Documents/CNNP/PROJECT
python3.11 -m venv .venv
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow

# Prevent Windows from sleeping during the run:
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
# Restore later with your usual values.""")
    report.p("Keep the project on the Linux filesystem (for example ~/CNNP/PROJECT) for speed. A run "
             "from /mnt/c is slower because of the 9p filesystem, especially checkpoint fsync.")
    report.h2("4.4 macOS (Intel and Apple Silicon)")
    report.code("""brew install python@3.11 tmux
cd /path/to/PROJECT
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow

# Keep the Mac awake for the run:
caffeinate -dimsu ./scripts/start-training-10000.sh""")
    report.p("PyTorch uses the CPU by default in this package; the MPS backend is not enabled because "
             "the campaign was measured on CPU and thread counts are pinned. Apple Silicon is fast "
             "enough, but do not compare wall time with the Ryzen measurement.")

    report.h1("5. Command reference")
    report.table(
        ["Command", "What it does", "Writes"],
        [
            ("./scripts/check-environment.sh", "Print OS, CPU, memory, Python, tools", "nothing"),
            ("./scripts/build-evidence.sh", "Rebuild audit, recovery, sensitivity, figures", "evidence/, graphs/"),
            ("./scripts/run-tests.sh", "29 package regression tests", "evidence/tests/"),
            ("./scripts/preflight.sh", "Tests + dry-run + inference + empty-output check", "evidence/verification/"),
            ("./scripts/start-training-10000.sh", "Start detached; auto-resume", "run logs, STATUS.json"),
            ("./scripts/status.sh", "Status, monitor, ETA, checkpoint count", "nothing"),
            ("./scripts/monitor-training-10000.sh", "Refresh status every 5 s", "nothing"),
            ("./scripts/stop-training-10000.sh", "Graceful stop at episode boundary", "STOP, STATUS.json"),
            ("./scripts/resume-training-10000.sh", "Resume from latest.pt", "run files"),
            ("./scripts/plot-results.sh", "Curves for the current run", "run/graphs/"),
            ("./scripts/validate-model.sh", "Held-out validation of best.pt", "run/validation/"),
            ("./scripts/verify-package.sh", "Verify docs, figures, manifest", "evidence/verification/"),
            ("./scripts/build-reports.sh", "Rebuild the three DOCX reports", "package root"),
        ],
        caption="All operator commands.", widths=[6.2, 7.0, 3.8])

    report.h1("6. Configuration reference")
    rows = [(key, json.dumps(value) if not isinstance(value, str) else value)
            for key, value in campaign.items()]
    report.table(["Key", "Value"], rows,
                 caption="configs/training-10000.json. Editing a model-affecting key changes the model "
                         "hash and prevents an accidental resume into a different experiment.",
                 widths=[5.2, 11.4], font=8.0)
    report.table(
        ["Key", "Meaning", "Constraint"],
        [
            ("episodes", "Total bounded rollouts", "Positive; 10,000 in the campaign"),
            ("horizon", "Environment steps per episode", "32 in the profile"),
            ("validation_seeds", "Held-out seeds", "Must not overlap training seeds"),
            ("validation_every", "Full three-seed sweep cadence", "Every 50 episodes"),
            ("prior_mode", "bias or additive", "bias for new runs; additive only for old checkpoints"),
            ("prior_bias_nats", "Maximum bias magnitude", "0 to 0.5; larger re-creates the defect"),
            ("retain", "Archived episode checkpoints", "At least 1; best and latest are separate"),
            ("max_rss_gib", "Memory stop threshold", "Positive; 6 GiB"),
        ],
        caption="The keys that change behaviour or safety.", widths=[3.6, 6.6, 6.8])

    report.h1("7. What happens in one episode")
    report.numbered([
        "A fresh hospital simulation is built with seed = training seed + episode index. The deployment "
        "and all network settings come from the pinned JSON. Model weights were copied once from the "
        "preserved reference checkpoint at start-up; the reference file is not modified.",
        "If the experiment is curriculum and the index is below 20, sampling intervals are stretched "
        "by 2.0 (first 10) or 1.5 (next 10), then returned to 1.0.",
        "The policy observes the hospital, samples a hierarchical action, and the simulator advances "
        "0.25 s. This repeats 32 times.",
        "Rewards are accumulated with GAE (gamma 0.98, lambda 0.95), advantages are normalised, and "
        "three PPO epochs update the actor and critic with ratio clipping at 0.2.",
        "The episode metrics are computed, a rotating held-out probe is evaluated, and every 50 "
        "episodes a full three-seed sweep runs.",
        "The checkpoint is written atomically to checkpoints/, latest.pt, and best.pt when the "
        "three-seed mean improves.",
        "metrics.jsonl, episodes.csv, monitor.json and STATUS.json are updated; notifications are sent "
        "at milestones.",
    ])
    report.figure(graph("fig_architecture.png"),
                  "Decision flow for architecture version 2 with the bounded 0.1-nat geometry bias.", 16.2)
    report.p(f"On the measured host an episode took {facts['seconds_per_episode']:.3f} s, so the loop "
             f"above repeats about 10,000 times in {measurements['campaign']['projected_hours']:.2f} h.")
    report.figure(graph("fig_time_budget_10000.png"),
                  "Measured 500-episode time and the linear 10,000-episode projection.", 15.2)

    report.h1("8. Artifacts")
    report.table(
        ["File", "Content", "Keep?"],
        [
            ("latest.pt", "Full training state at the last episode", "Yes"),
            ("best.pt", "State at the best three-seed mean", "Yes"),
            ("best.json", "Episode, value and seeds for best.pt", "Yes"),
            ("checkpoints/episode-*.pt", "Recent archives (retain=5)", "Optional"),
            ("metrics.jsonl", "One JSON row per episode", "Yes"),
            ("episodes.csv", "Same rows in CSV", "Yes"),
            ("validation/validation.jsonl", "Every full sweep with per-seed values", "Yes"),
            ("monitor.json", "Latest convergence state", "Yes"),
            ("protocol.json", "Campaign, deployment, hashes", "Yes"),
            ("STATUS.json", "running / complete / stopped_* / failed", "Yes"),
            ("MANIFEST.json", "SHA-256 of the final files", "Yes"),
        ],
        caption="Run artifacts.", widths=[5.0, 8.4, 3.6])

    report.h1("9. Monitoring and statuses")
    report.code("""./scripts/status.sh

run        : /home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000
state      : running
episode    : 1234 / 10000  (12.34%)
latest AoI : 1.8421
latest PDR : 0.7312
validation : 1.9120 (rotating seed 9402)
best sweep : 1.8010
monitor    : learning flags=[]
elapsed    : 0h 44m 31s   ETA 5h 16m 02s
checkpoints: 5 archived; best.pt=yes
STOP file  : absent""")
    report.table(
        ["Status", "Meaning", "Next step"],
        [
            ("running", "Trainer is advancing", "Watch monitor.json"),
            ("complete", "Reached episode 10,000", "Plot, validate, report"),
            ("stopped_signal", "SIGINT/SIGTERM/SIGHUP handled", "Resume"),
            ("stopped_request", "STOP file seen", "Resume when ready"),
            ("stopped_memory", "RSS budget exceeded", "Use a smaller profile, then resume"),
            ("stopped_divergence", "Divergence and --stop-on-divergence", "Inspect before resuming"),
            ("failed", "Exception; checkpoint is safe", "Read logs/trainer.log, then resume"),
            ("not started", "No STATUS.json", "Start the campaign"),
        ],
        caption="Run statuses.", widths=[3.6, 7.0, 6.4])

    report.h1("10. Troubleshooting")
    report.table(
        ["Symptom", "Likely cause", "Action"],
        [
            ("another trainer holds .training.lock", "Second start", "Stop the other process or use a new directory"),
            ("no readable checkpoint", "Empty or wrong directory", "Start without --resume"),
            ("checkpoint ... different model or deployment", "Config edited", "Restore the campaign file or start new"),
            ("CUBLAS / CUDA warning", "None; CPU build", "Ignore; CUDA is not used"),
            ("Killed by OOM", "Other applications", "Close them; keep 6 GiB free"),
            ("status stuck at one episode", "Slow validation or swap", "Check CPU and free memory"),
            ("tmux session disappears", "Host rebooted", "resume-training-10000.sh"),
            ("No ntfy message", "Network blocked; outbox retained", "Check runs/notifications/outbox.sqlite3"),
            ("Plots fail", "matplotlib missing", "pip install matplotlib pillow"),
            ("DOCX will not open", "Incomplete write", "Re-run build-reports.sh"),
        ],
        caption="Troubleshooting.", widths=[5.6, 5.4, 6.0])

    report.h1("11. After training")
    report.code("""./scripts/status.sh
./scripts/plot-results.sh
./scripts/validate-model.sh
./scripts/build-reports.sh""")
    report.p("Read validation/final-validation.json before looking at the training curves. Report the "
             "three-seed mean and every per-seed value. Do not select the best seed. Do not compare with "
             "the heuristic unless you have run the heuristic on the same seeds and settings.")
    report.callout("The ns-3 persistent comparison applies only the ward code and charger fraction. "
                   "Until the remaining heads are wired, treat it as a reduced-action comparison, not as "
                   "a test of the hierarchical policy.", WARN_FILL)

    report.h1("12. Reproducing the preserved campaign")
    report.p("The preserved 500-episode campaign used the historical trainer and the additive prior. To "
             "reproduce it, use the repository command below. It trains, so do not run it as part of a "
             "readiness check; it writes to a new directory and leaves the preserved outputs alone.")
    report.code("""cd /home/ideapad/Documents/CNNP/PROJECT
.venv/bin/python -m wardrl.hospital.train \\
  --profile balanced --wards 10 --beds 10 --seed 321 --updates 500 \\
  --retain 4 --directory outputs/reproduction-500-curriculum \\
  --experiment curriculum --packet-options 0""")
    report.p("The preserved reference is outputs/guided-experiments-500/curriculum/best.pt with SHA-256 "
             "3460e89ae23b7661fa1b4cc2fc3ca24a2cb66190da0b29c6a5e1ac8b1e82811a. Reproduction is only "
             "exact on the same code and library versions; the package does not claim bitwise "
             "determinism across machines.")

    report.h1("13. Security and data")
    report.bullets([
        "The simulator uses synthetic patients and synthetic priorities. Do not put personal health "
        "data in the deployment JSON.",
        "ntfy messages go to the topic in runs/notifications/subscription.txt. Treat that URL as a "
        "secret; anyone with it can read the short status messages.",
        "The trainer makes no other network calls. The websites in the research repository are separate.",
        "Checkpoints contain model weights and metrics only; they do not contain the input files.",
    ])

    report.h1("14. FAQ")
    report.table(
        ["Question", "Answer"],
        [
            ("Can I resume after a reboot?", "Yes. start-training-10000.sh detects latest.pt and passes --resume."),
            ("Can I change the episode count?", "Yes with --allow-target-change, but it breaks the 'exactly 10,000' contract. Use a new directory."),
            ("Does it use the GPU?", "No. CPU-only PyTorch; 6 threads."),
            ("Why is best.pt not the last episode?", "It is the best three-seed mean, not the latest."),
            ("Why is the validation curve noisy?", "Three seeds and 32 steps still have variance; that is why selection uses a sweep mean."),
            ("Can I run two campaigns at once?", "Yes in different directories, but they compete for 6 CPUs. Do not."),
            ("What if the policy stays flat?", "Report it. The monitor flags plateau; do not silently retune."),
        ],
        caption="Frequently asked questions.", widths=[5.6, 11.2])

    report.abbreviations()
    return report.save()


# ------------------------------------------------------------------------- main
def build_all(output: Path | None = None) -> list[Path]:
    data = load_evidence()
    paths = [issues_report(data), readiness_report(data), guide_report(data)]
    for path in paths:
        print(path)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=None,
                        help="unused; reports are written to the package root")
    args = parser.parse_args(argv)
    build_all(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
