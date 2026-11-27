"""从序章中文维护稿生成试读 PDF，输出到本卷 tmp。"""
from pathlib import Path
import os
import re
import sys
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

VOLUME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VOLUME.parents[2] / "cambridge_history/china/scripts"))
import volume15_typography  # 复用仓库的中文标点禁则与行末断行。

SOURCE = VOLUME / "中文译稿/00_序章.md"
OUTPUT = VOLUME / "tmp/21-序章-中文试读.pdf"
W, H = 176 * mm, 250 * mm
MARGIN = 19 * mm
INK = colors.HexColor("#253640")
ACCENT = colors.HexColor("#743e36")


def style(name, font="Song", size=12, leading=20, **kwargs):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          textColor=INK, wordWrap="CJK", **kwargs)


def paragraph(value, fmt):
    value = re.sub(r"\*\*(.*?)\*\*", r'<font name="Hei">\1</font>', escape(value))
    return Paragraph(value, fmt)


def make_blocks():
    prose = style("prose", firstLineIndent=24, spaceAfter=6)
    quote = style("quote", size=11, leading=18, leftIndent=19, rightIndent=13,
                  spaceBefore=3, spaceAfter=9)
    title = style("title", "Hei", 21, 31, spaceAfter=15, keepWithNext=True)
    heading = style("heading", "Hei", 14, 22, spaceBefore=10, spaceAfter=4, keepWithNext=True)
    editor_note = style("editor-note", size=10, leading=16, leftIndent=15, rightIndent=9, spaceAfter=8)
    caption = style("caption", size=10, leading=16)
    cell = style("cell", size=9, leading=14, alignment=1)
    column_heading = style("column-heading", size=8, leading=13, alignment=1)
    stripped = re.sub(r'<a id="pdf-\d+"></a><!--.*?-->', "", SOURCE.read_text(encoding="utf-8"))
    blocks = iter(re.split(r"\n\s*\n", stripped.strip()))
    for block in blocks:
        block = block.strip()
        if block.startswith("# "):
            yield paragraph(block[2:], title)
        elif block.startswith("## "):
            yield paragraph(block[3:], heading)
        elif block.startswith("!["):
            path = re.fullmatch(r"!\[.*?\]\((.*?)\)", block)[1]
            picture = Image(str(SOURCE.parent / path))
            picture._restrictSize(34 * mm, 38 * mm)
            legend = paragraph(next(blocks).strip(), caption)
            row = Table([[picture, legend]], colWidths=[40 * mm, 85 * mm], hAlign="CENTER")
            row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                     ("LINEBELOW", (0, 0), (-1, -1), .35, colors.lightgrey)]))
            row.spaceBefore, row.spaceAfter = 4, 9
            yield row
        elif block.startswith("〔译校记〕"):
            yield paragraph(block, editor_note)
        elif block.startswith(">"):
            lines = [line.lstrip("> ").strip() for line in block.splitlines()]
            yield Paragraph("<br/>".join(escape(v) for v in lines if v), quote)
        elif block == "**主要国家的国力**":
            table_block = next(blocks)
            data = [[part.strip() for part in line.strip().strip("|").split("|")]
                    for line in table_block.splitlines() if "---" not in line]
            header = [Paragraph(escape(v).replace("（", "<br/>（"), column_heading) for v in data[0]]
            rows = [header] + [[paragraph(v, cell) for v in row] for row in data[1:]]
            table = Table(rows, colWidths=[14 * mm, 23 * mm, 19 * mm, 21 * mm,
                                           21 * mm, 17 * mm, 17 * mm], repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eceb")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f7f5")]),
                ("LINEBELOW", (0, -1), (-1, -1), .5, INK),
                ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]))
            table.spaceAfter = 4
            yield KeepTogether([paragraph("主要国家的国力", heading), table,
                                paragraph(next(blocks).strip(), caption)])
        else:
            yield paragraph(block, prose)


class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style.name in ("heading", "title"):
            key = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(key, self.frame._y + item.height)
            self.canv.addOutlineEntry(key, key, int(item.style.name == "heading"))


def running_text(canvas, doc):
    canvas.setFillColor(ACCENT)
    canvas.setFont("Hei", 9)
    canvas.drawString(MARGIN, H - 12 * mm, "讲谈社《日本的历史》  ·  第二十一卷")
    canvas.drawRightString(W - MARGIN, H - 12 * mm, "明治人的才干")
    canvas.setStrokeColor(colors.HexColor("#ccbeb4"))
    canvas.line(MARGIN, H - 15 * mm, W - MARGIN, H - 15 * mm)
    canvas.setFont("Song", 9)
    canvas.drawString(MARGIN, 11 * mm, "佐佐木隆　｜　序章阶段译稿　·　原书第 7—21 页")
    canvas.drawRightString(W - MARGIN, 11 * mm, str(doc.page))


if __name__ == "__main__":
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    pdfmetrics.registerFont(TTFont("Song", str(fonts / "simsun.ttc"), subfontIndex=0))
    pdfmetrics.registerFont(TTFont("Hei", str(fonts / "msyhbd.ttc"), subfontIndex=0))
    OUTPUT.parent.mkdir(exist_ok=True)
    doc = Reader(str(OUTPUT), pagesize=(W, H), leftMargin=MARGIN, rightMargin=MARGIN,
                 topMargin=20 * mm, bottomMargin=18 * mm, title="明治人的才干 · 序章（阶段译稿）",
                 author="佐佐木隆（著）")
    doc.build(list(make_blocks()), onFirstPage=running_text, onLaterPages=running_text)
    print(OUTPUT)
