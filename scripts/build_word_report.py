#!/usr/bin/env python3
"""Render the final research report from Markdown into a Word document.

The Markdown file is the single source of truth; this converter supports the
subset of Markdown used in docs/FINAL_RESEARCH_REPORT.md: level 1-3 headings,
paragraphs with **bold** and `code` spans, bullet and numbered lists, pipe
tables, fenced code blocks and image references. Tables are real Word tables so
they stay editable.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def add_runs(paragraph, text):
    for token in INLINE.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "DejaVu Sans Mono"
            run.font.size = Pt(9)
        elif token.startswith("*") and token.endswith("*") and len(token) > 2:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        else:
            paragraph.add_run(token)


def flush_table(document, rows):
    if not rows:
        return
    columns = len(rows[0])
    table = document.add_table(rows=0, cols=columns)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for index, row in enumerate(rows):
        cells = table.add_row().cells
        for position, value in enumerate(row):
            cells[position].text = ""
            paragraph = cells[position].paragraphs[0]
            add_runs(paragraph, value)
            for run in paragraph.runs:
                run.font.size = Pt(8.5)
                if index == 0:
                    run.bold = True
    document.add_paragraph()


def build(markdown, output, figures_root):
    lines = markdown.splitlines()
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    section = document.sections[0]
    section.left_margin = section.right_margin = Inches(.9)
    section.top_margin = section.bottom_margin = Inches(.8)
    for level in (1, 2, 3):
        document.styles[f"Heading {level}"].font.color.rgb = RGBColor(0x1F, 0x3B, 0x57)

    index = 0
    table_rows = []
    in_code = False
    code_lines = []
    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()
        if in_code:
            if stripped.startswith("```"):
                paragraph = document.add_paragraph()
                run = paragraph.add_run("\n".join(code_lines))
                run.font.name = "DejaVu Sans Mono"
                run.font.size = Pt(8)
                in_code, code_lines = False, []
            else:
                code_lines.append(line)
            index += 1
            continue
        if stripped.startswith("```"):
            in_code = True
            index += 1
            continue
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            # Generated-section markers and one-shot placeholders are anchors for
            # scripts/fill_report_sections.py, not report content.
            index += 1
            continue
        if stripped.startswith("|"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                table_rows.append(cells)
            index += 1
            continue
        if table_rows:
            flush_table(document, table_rows)
            table_rows = []
        if not stripped:
            index += 1
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            document.add_heading(heading.group(2), level=level)
            index += 1
            continue
        image = re.match(r"^!\[(.*)\]\((.*)\)$", stripped)
        if image:
            path = Path(image.group(2))
            if not path.is_absolute():
                path = figures_root / path
            if path.is_file():
                document.add_picture(str(path), width=Inches(6.2))
                caption = document.add_paragraph(image.group(1))
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption.runs[0].italic = True
                caption.runs[0].font.size = Pt(8.5)
            else:
                document.add_paragraph(f"[missing figure: {image.group(2)}]")
            index += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            index += 1
            continue
        if stripped.startswith("- "):
            paragraph = document.add_paragraph(style="List Bullet")
            add_runs(paragraph, stripped[2:])
            index += 1
            continue
        numbered = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if numbered:
            paragraph = document.add_paragraph(style="List Number")
            add_runs(paragraph, numbered.group(2))
            index += 1
            continue
        if stripped.startswith("> "):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Inches(.3)
            run = paragraph.add_run(stripped[2:])
            run.italic = True
            index += 1
            continue
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        add_runs(paragraph, stripped)
        index += 1
    if table_rows:
        flush_table(document, table_rows)
    if code_lines:
        paragraph = document.add_paragraph()
        run = paragraph.add_run("\n".join(code_lines))
        run.font.name = "DejaVu Sans Mono"
        run.font.size = Pt(8)
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT / "docs/FINAL_RESEARCH_REPORT.md")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "docs/FINAL_RESEARCH_REPORT.docx")
    parser.add_argument("--figures", type=Path,
                        default=ROOT / "outputs/final-research/figures")
    args = parser.parse_args()
    path = build(args.source.read_text(), args.output, args.figures)
    print(f"wrote {path} ({path.stat().st_size/1024:.0f} KiB)")


if __name__ == "__main__":
    main()
