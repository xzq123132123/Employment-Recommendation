# -*- coding: utf-8 -*-
"""Career Compass 报告导出：把 Markdown 报告排成 Word (.docx) 与 PDF。"""
from __future__ import annotations

import io
import re
import unicodedata
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import PageBreak, Paragraph as RLParagraph, SimpleDocTemplate, Spacer, Table as RLTable, TableStyle


# ── Markdown 解析（只处理 generate_report 会生成的语法） ─────────────────

def _strip_inline(text: str) -> str:
    text = text.replace("**", "")
    text = re.sub(r"`([^`]*)`", r"\1", text)
    if text.startswith("*") and text.endswith("*") and len(text) > 1:
        text = text[1:-1]
    return text.strip()


def parse_report_blocks(markdown_text: str) -> list[tuple]:
    """把报告 Markdown 解析为 (kind, payload) 的块列表：h1/h2/h3/p/quote/bullet/number/table。"""
    lines = markdown_text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s == "---":
            i += 1
            continue
        if s.startswith("### "):
            blocks.append(("h3", _strip_inline(s[4:])))
            i += 1
            continue
        if s.startswith("## "):
            blocks.append(("h2", _strip_inline(s[3:])))
            i += 1
            continue
        if s.startswith("# "):
            blocks.append(("h1", _strip_inline(s[2:])))
            i += 1
            continue
        if s.startswith(">"):
            blocks.append(("quote", _strip_inline(s.lstrip("> "))))
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and ("|---" in lines[i + 1].replace(" ", "").lower() or "|" in lines[i + 1]):
            # Markdown table: collect consecutive lines starting with |
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if cells and all(not cell or set(cell.replace("-", "").replace(":", "").strip()) == set() for cell in cells) and any("-" in cell for cell in cells):
                    i += 1
                    continue
                rows.append([_strip_inline(c) for c in cells])
                i += 1
            if rows and all(c == "" or set(c.replace("-", "").replace(":", "").strip()) == set() for c in rows[0]):
                rows = rows[1:]
            blocks.append(("table", rows))
            continue
        if s.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(_strip_inline(lines[i].strip()[2:]))
                i += 1
            blocks.append(("bullets", items))
            continue
        if re.match(r"^\d+\.\s", s):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s", lines[i].strip()):
                items.append(_strip_inline(re.sub(r"^\d+\.\s+", "", lines[i].strip())))
                i += 1
            blocks.append(("numbered", items))
            continue
        blocks.append(("p", _strip_inline(s)))
        i += 1
    return blocks


# ── DOCX ───────────────────────────────────────────────────────────────

def _set_run_font(run, size=None, bold=None, color=None, name="Microsoft YaHei"):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def _shade_cell(cell, fill: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    paragraph._p.append(fld)
    run2 = paragraph.add_run(" 页")
    _set_run_font(run, 8, color="64748B")
    _set_run_font(run2, 8, color="64748B")


def build_docx_report(markdown_text: str) -> bytes:
    """把 Markdown 报告排成 Word 文档，返回 .docx 二进制。"""
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2)
    sec.bottom_margin = Cm(2)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)

    # 基础字体
    styles = doc.styles
    for sname in ["Normal", "Title", "Heading 1", "Heading 2", "Heading 3"]:
        st = styles[sname]
        st.font.name = "Microsoft YaHei"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        if sname == "Normal":
            st.font.size = Pt(10.5)
    styles["Normal"].paragraph_format.line_spacing = 1.25

    # 封面
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Career Compass")
    _set_run_font(r, 34, True, "4F46E5")
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("个人职业与学习规划报告")
    _set_run_font(r2, 24, True, "1E1B4B")
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run("从你的专业出发，找到下一站")
    _set_run_font(r3, 12, False, "64748B")
    doc.add_paragraph()
    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r4 = p4.add_run("生成时间：" + datetime.now().strftime("%Y-%m-%d %H:%M") + "\nCareer Compass 2.0 · 专业就业与学习路线 AI")
    _set_run_font(r4, 9, False, "94A3B8")
    doc.add_page_break()

    # 页脚
    footer_p = sec.footer.paragraphs[0]
    footer_p.text = "Career Compass · 个人职业与学习规划报告"
    if footer_p.runs:
        _set_run_font(footer_p.runs[0], 8, color="64748B")
    _add_page_number(sec.footer.add_paragraph())

    blocks = parse_report_blocks(markdown_text)
    for kind, payload in blocks:
        if kind == "h1":
            continue  # 封面已有主标题
        if kind == "h2":
            h = doc.add_heading(payload, level=1)
            for rr in h.runs:
                _set_run_font(rr, 16, True, "312E81")
        elif kind == "h3":
            h = doc.add_heading(payload, level=2)
            for rr in h.runs:
                _set_run_font(rr, 12.5, True, "1E40AF")
        elif kind == "quote":
            p = doc.add_paragraph()
            rr = p.add_run(payload)
            _set_run_font(rr, 9.5, False, "64748B")
            p.paragraph_format.left_indent = Cm(0.3)
        elif kind == "p":
            p = doc.add_paragraph()
            rr = p.add_run(payload)
            _set_run_font(rr, 10.5)
        elif kind == "bullets":
            for item in payload:
                p = doc.add_paragraph(style="List Bullet")
                rr = p.add_run(item)
                _set_run_font(rr, 10.5)
        elif kind == "numbered":
            for item in payload:
                p = doc.add_paragraph(style="List Number")
                rr = p.add_run(item)
                _set_run_font(rr, 10.5)
        elif kind == "table":
            if not payload:
                continue
            ncol = max(len(x) for x in payload)
            rows = [x + [""] * (ncol - len(x)) for x in payload]
            table = doc.add_table(rows=len(rows), cols=ncol)
            table.style = "Table Grid"
            table.alignment = 1
            for i, row in enumerate(rows):
                for j, val in enumerate(row):
                    cell = table.cell(i, j)
                    cell.text = val
                    if i == 0:
                        _shade_cell(cell, "E0E7FF")
                    for para in cell.paragraphs:
                        for rr in para.runs:
                            _set_run_font(rr, 8.5, bold=(i == 0), color="312E81" if i == 0 else "1E293B")
            doc.add_paragraph()

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# ── PDF ────────────────────────────────────────────────────────────────

_ST = "STSong-Light"


def _pdf_styles():
    pdfmetrics.registerFont(UnicodeCIDFont(_ST))
    return {
        "title": ParagraphStyle("cc_title", fontName=_ST, fontSize=28, leading=38, textColor=colors.HexColor("#4F46E5"), alignment=1),
        "subtitle": ParagraphStyle("cc_subtitle", fontName=_ST, fontSize=20, leading=28, textColor=colors.HexColor("#1E1B4B"), alignment=1),
        "small": ParagraphStyle("cc_small", fontName=_ST, fontSize=9, leading=14, textColor=colors.HexColor("#64748B"), alignment=1),
        "h1": ParagraphStyle("cc_h1", fontName=_ST, fontSize=17, leading=23, textColor=colors.HexColor("#312E81"), spaceBefore=13, spaceAfter=6),
        "h2": ParagraphStyle("cc_h2", fontName=_ST, fontSize=12.5, leading=18, textColor=colors.HexColor("#1E40AF"), spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("cc_body", fontName=_ST, fontSize=10.5, leading=17, textColor=colors.HexColor("#1E293B"), wordWrap="CJK", spaceAfter=3),
        "quote": ParagraphStyle("cc_quote", fontName=_ST, fontSize=9.5, leading=15, textColor=colors.HexColor("#64748B"), leftIndent=10, wordWrap="CJK"),
        "cell": ParagraphStyle("cc_cell", fontName=_ST, fontSize=8.5, leading=12, textColor=colors.HexColor("#1E293B"), wordWrap="CJK"),
        "cellh": ParagraphStyle("cc_cellh", fontName=_ST, fontSize=8.5, leading=12, textColor=colors.white, wordWrap="CJK"),
        "bullet": ParagraphStyle("cc_bullet", fontName=_ST, fontSize=10.5, leading=17, leftIndent=12, bulletIndent=0,
                                 textColor=colors.HexColor("#1E293B"), wordWrap="CJK", spaceAfter=2,
                                 bulletFontName="Helvetica", bulletFontSize=10),
    }


def _pdf_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(_ST, 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(20 * mm, 12 * mm, "Career Compass · 个人职业与学习规划报告")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def _pdf_clean(value):
    """PDF CID 字体不含 emoji：去掉符号类字符，避免变成方块。"""
    if isinstance(value, str):
        return "".join(ch for ch in value if unicodedata.category(ch) != "So" and ch not in "\ufe0f\u200d").strip()
    if isinstance(value, list):
        return [_pdf_clean(x) for x in value]
    return value


def build_pdf_report(markdown_text: str) -> bytes:
    """把 Markdown 报告排成 A4 PDF，返回 .pdf 二进制。"""
    st = _pdf_styles()
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Career Compass 个人职业与学习规划报告", author="Career Compass 2.0")
    story = [Spacer(1, 80), RLParagraph("Career Compass", st["title"]), Spacer(1, 6),
             RLParagraph("个人职业与学习规划报告", st["subtitle"]), Spacer(1, 12),
             RLParagraph("从你的专业出发，找到下一站", st["small"]), Spacer(1, 4),
             RLParagraph("生成时间：" + datetime.now().strftime("%Y-%m-%d %H:%M") + "<br/>Career Compass 2.0 · 专业就业与学习路线 AI", st["small"]),
             PageBreak()]

    for kind, payload in parse_report_blocks(markdown_text):
        payload = _pdf_clean(payload)
        if kind == "h1":
            continue
        if kind == "h2":
            story.append(RLParagraph(xml_escape(payload), st["h1"]))
        elif kind == "h3":
            story.append(RLParagraph(xml_escape(payload), st["h2"]))
        elif kind == "quote":
            story.append(RLParagraph(xml_escape(payload), st["quote"]))
        elif kind == "p":
            story.append(RLParagraph(xml_escape(payload), st["body"]))
        elif kind == "bullets":
            for item in payload:
                story.append(RLParagraph(xml_escape(item), st["bullet"], bulletText="•"))
        elif kind == "numbered":
            for n, item in enumerate(payload, 1):
                story.append(RLParagraph(xml_escape(f"{n}. {item}"), st["body"]))
        elif kind == "table" and payload:
            data = [[RLParagraph(xml_escape(c), st["cellh"] if i == 0 else st["cell"]) for c in row] for i, row in enumerate(payload)]
            t = RLTable(data, repeatRows=1, hAlign="LEFT")
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFF")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C7D2FE")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t)
            story.append(Spacer(1, 6))

    doc.build(story, onFirstPage=_pdf_footer, onLaterPages=_pdf_footer)
    return out.getvalue()
