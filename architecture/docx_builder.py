"""Render document blocks to a Word (.docx) file with PANW-style formatting."""

import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

TBC = '[To be confirmed]'
ORANGE = RGBColor(0xFA, 0x58, 0x2D)
DARK = RGBColor(0x0C, 0x18, 0x24)
GREY = RGBColor(0x6B, 0x77, 0x85)
FONT = 'Calibri'


def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_fill)
    tcPr.append(shd)


def _field(run, instr):
    for kind, text in (('begin', None), (None, instr), ('end', None)):
        if kind:
            el = OxmlElement('w:fldChar')
            el.set(qn('w:fldCharType'), kind)
        else:
            el = OxmlElement('w:instrText')
            el.set(qn('xml:space'), 'preserve')
            el.text = text
        run._r.append(el)


def _runs(par, text, size=None, color=None, italic=False, bold=False):
    """Add text with **bold** markup; highlight any '[To be confirmed]' marker."""
    for i, seg in enumerate(re.split(r'\*\*', text)):
        for j, part in enumerate(re.split(r'(\[To be confirmed\])', seg)):
            if not part:
                continue
            run = par.add_run(part)
            run.font.name = FONT
            run.bold = bold or (i % 2 == 1)
            run.italic = italic
            if size:
                run.font.size = Pt(size)
            if color is not None:
                run.font.color.rgb = color
            if part == TBC:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def _style_doc(doc):
    st = doc.styles['Normal']
    st.font.name = FONT
    st.font.size = Pt(10.5)
    for name, size, color in (('Heading 1', 18, ORANGE), ('Heading 2', 14, DARK), ('Heading 3', 12, DARK)):
        h = doc.styles[name]
        h.font.name = FONT
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.color.rgb = color
    for s in doc.sections:
        s.left_margin = s.right_margin = Inches(0.9)
        s.top_margin = Inches(0.9)
        s.bottom_margin = Inches(0.8)


def _footer(doc, confidentiality, customer):
    sec = doc.sections[0]
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _runs(p, f'{confidentiality}  |  {customer} - PAN-OS SD-WAN Solution Architecture  |  Page ',
          size=8, color=GREY)
    r = p.add_run()
    r.font.size = Pt(8)
    r.font.color.rgb = GREY
    _field(r, 'PAGE')


def _header(doc, customer, doc_id):
    p = doc.sections[0].header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _runs(p, f'{customer}  |  PAN-OS SD-WAN Solution Architecture' + (f'  |  {doc_id}' if doc_id else ''),
          size=8, color=GREY)


def _table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ''
        _runs(c.paragraphs[0], str(h), size=9, color=RGBColor(255, 255, 255), bold=True)
        _shade(c, '0C1824')
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ''
            _runs(cells[i].paragraphs[0], str(val) if val not in (None, '') else '', size=9)
            if ri % 2 == 1:
                _shade(cells[i], 'F3F5F8')
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph()
    return t


def render(blocks, output_path, customer, confidentiality, doc_id=''):
    doc = Document()
    _style_doc(doc)
    _footer(doc, confidentiality, customer)
    _header(doc, customer, doc_id)

    for b in blocks:
        kind = b[0]
        if kind == 'title':
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(36)
            _runs(p, b[1], size=30, color=ORANGE, bold=True)
            p = doc.add_paragraph()
            _runs(p, b[2], size=16, color=DARK)
            doc.add_paragraph()
        elif kind == 'logo':
            doc.add_picture(b[1], height=Inches(0.9))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif kind == 'meta':
            t = doc.add_table(rows=0, cols=2)
            t.style = 'Table Grid'
            for k, v in b[1]:
                cells = t.add_row().cells
                cells[0].text = ''
                cells[1].text = ''
                _runs(cells[0].paragraphs[0], k, size=10, bold=True)
                _shade(cells[0], 'F3F5F8')
                _runs(cells[1].paragraphs[0], v, size=10)
                cells[0].width = Inches(1.9)
                cells[1].width = Inches(4.9)
            doc.add_paragraph()
        elif kind == 'h1':
            doc.add_heading(b[1], level=1)
        elif kind == 'h2':
            doc.add_heading(b[1], level=2)
        elif kind == 'h3':
            doc.add_heading(b[1], level=3)
        elif kind == 'p':
            _runs(doc.add_paragraph(), b[1])
        elif kind == 'bullets':
            for item in b[1]:
                _runs(doc.add_paragraph(style='List Bullet'), item)
        elif kind == 'numbered':
            for item in b[1]:
                _runs(doc.add_paragraph(style='List Number'), item)
        elif kind == 'table':
            _table(doc, b[1], b[2], b[3] if len(b) > 3 else None)
        elif kind == 'image':
            doc.add_picture(b[1], width=Inches(b[3] if len(b) > 3 else 6.5))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _runs(cap, b[2], size=9, color=GREY, italic=True)
        elif kind == 'note':
            _runs(doc.add_paragraph(), b[1], size=9, color=GREY, italic=True)
        elif kind == 'pagebreak':
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif kind == 'toc':
            doc.add_heading('Contents', level=1)
            p = doc.add_paragraph()
            _field(p.add_run(), 'TOC \\o "1-2" \\h \\z \\u')
            _runs(doc.add_paragraph(),
                  'Right-click the table of contents in Word and choose Update Field to refresh page numbers.',
                  size=8, color=GREY, italic=True)
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # Ask Word to refresh fields (TOC) on open
    settings = doc.settings.element
    upd = OxmlElement('w:updateFields')
    upd.set(qn('w:val'), 'true')
    settings.append(upd)

    doc.save(output_path)
    return output_path
