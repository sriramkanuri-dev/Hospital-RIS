"""Shared python-docx helpers for the two final Word documents."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

INK = RGBColor(0x1F, 0x1F, 0x1F)
CAPTION = RGBColor(0x5E, 0x5D, 0x59)
HEAD_FILL = "E8EEF6"


def set_font(style, name, size=None, bold=None, color=None):
    style.font.name = name
    if size:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), name)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]


def fix_table_width(t, widths):
    """Fixed layout with an explicit grid, so LibreOffice and Word keep the table inside its column."""
    from docx.shared import Inches as _In
    tblPr = t._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for e in tblPr.findall(qn(tag)):
            tblPr.remove(e)
    tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(int(sum(widths) * 1440))); tw.set(qn("w:type"), "dxa"); tblPr.append(tw)
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    for i, w in enumerate(widths):
        t.columns[i].width = _In(w)


class Doc:
    def __init__(self, body_font="Calibri", head_font="Georgia", body_size=11, margins=0.75):
        self.d = Document()
        s = self.d.sections[0]
        s.page_width, s.page_height = Inches(8.5), Inches(11)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(s, side, Inches(margins))
        st = self.d.styles
        set_font(st["Normal"], body_font, body_size, color=INK)
        st["Normal"].paragraph_format.space_after = Pt(4)
        st["Normal"].paragraph_format.line_spacing = 1.05
        for name, size, before, after in (("Title", 20, 0, 2), ("Heading 1", 14, 8, 3), ("Heading 2", 12, 6, 2), ("Heading 3", 11, 4, 2)):
            set_font(st[name], head_font, size, bold=True, color=INK)
            st[name].paragraph_format.space_before = Pt(before)
            st[name].paragraph_format.space_after = Pt(after)
            st[name].paragraph_format.keep_with_next = True
        for name in ("List Bullet", "List Number"):
            set_font(st[name], body_font, body_size)
            st[name].paragraph_format.space_after = Pt(1)
        self.body_size = body_size
        self.fig = 0
        self.tab = 0

    # text -------------------------------------------------------------------------------------------
    def h(self, text, level=1):
        return self.d.add_heading(text, level=level)

    def p(self, text="", bold_prefix=None, size=None, italic=False, align=None, after=None, color=None):
        para = self.d.add_paragraph()
        if bold_prefix:
            r = para.add_run(bold_prefix); r.bold = True
            if size:
                r.font.size = Pt(size)
        r = para.add_run(text); r.italic = italic
        if size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
        if align:
            para.alignment = align
        if after is not None:
            para.paragraph_format.space_after = Pt(after)
        return para

    def runs(self, parts, size=None, after=None, align=None):
        """parts: list of (text, style) with style in {'', 'b', 'i', 'sub', 'sup'}."""
        para = self.d.add_paragraph()
        for text, sty in parts:
            r = para.add_run(text)
            r.bold = "b" in sty; r.italic = "i" in sty
            r.font.subscript = "sub" in sty; r.font.superscript = "sup" in sty
            if size:
                r.font.size = Pt(size)
        if after is not None:
            para.paragraph_format.space_after = Pt(after)
        if align:
            para.alignment = align
        return para

    def bullets(self, items, size=None):
        for it in items:
            para = self.d.add_paragraph(style="List Bullet")
            if isinstance(it, tuple):
                r = para.add_run(it[0]); r.bold = True
                if size:
                    r.font.size = Pt(size)
                r = para.add_run(it[1])
            else:
                r = para.add_run(it)
            if size:
                r.font.size = Pt(size)

    def eq(self, text, size=10.5, after=2):
        para = self.d.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.space_before = Pt(1); para.paragraph_format.space_after = Pt(after)
        r = para.add_run(text)
        r.font.name = "Cambria Math"; r.font.size = Pt(size)
        r.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), "Cambria Math")
        return para

    def caption(self, kind, text, size=9):
        if kind == "Figure":
            self.fig += 1; label = f"Figure {self.fig}. "
        else:
            self.tab += 1; label = f"Table {self.tab}. "
        para = self.d.add_paragraph()
        r = para.add_run(label); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = CAPTION
        r = para.add_run(text); r.font.size = Pt(size); r.font.color.rgb = CAPTION
        para.paragraph_format.space_after = Pt(5)
        if kind == "Table":
            para.paragraph_format.keep_with_next = True
            para.paragraph_format.space_after = Pt(2)
        return para

    def figure(self, path, title, explain, width=7.0, size=9):
        para = self.d.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.paragraph_format.space_after = Pt(1)
        para.add_run().add_picture(str(path), width=Inches(width))
        c = self.caption("Figure", title + " ", size=size)
        r = c.add_run(explain); r.font.size = Pt(size); r.font.color.rgb = INK
        return c

    def shade(self, cell, fill):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
        tcPr.append(shd)

    def table(self, title, header, rows, widths, size=8.5, bold_first=False, caption_size=9, spacer=True):
        if title:
            self.caption("Table", title, size=caption_size)
        t = self.d.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
        for i, htxt in enumerate(header):
            c = t.rows[0].cells[i]; c.text = ""
            r = c.paragraphs[0].add_run(htxt); r.bold = True; r.font.size = Pt(size)
            self.shade(c, HEAD_FILL)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                r = cells[i].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
                if bold_first and i == 0:
                    r.bold = True
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
                for para in row.cells[i].paragraphs:
                    para.paragraph_format.space_after = Pt(0)
                    para.paragraph_format.line_spacing = 1.0
        fix_table_width(t, widths)
        # repeat header row
        trPr = t.rows[0]._tr.get_or_add_trPr(); th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
        if spacer:
            self.d.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def page_numbers(self, prefix=""):
        for s in self.d.sections:
            para = s.footer.paragraphs[0]
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if prefix:
                r = para.add_run(prefix); r.font.size = Pt(8.5); r.font.color.rgb = CAPTION
            r = para.add_run()
            for t, txt in (("begin", None), (None, "PAGE"), ("end", None)):
                if t:
                    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), t); r._r.append(fc)
                else:
                    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
            r.font.size = Pt(8.5); r.font.color.rgb = CAPTION

    def save(self, path):
        self.d.core_properties.author = "[AUTHORS]"
        self.d.core_properties.title = "MAHDRL"
        self.d.core_properties.comments = ""
        self.d.core_properties.last_modified_by = "[AUTHORS]"
        self.d.save(str(path))
