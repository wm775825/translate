"""从本卷中文维护稿排印序章试读，输出只写入本卷 tmp。"""
import os
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[2] / "cambridge_history/china/scripts"))
import volume15_typography  # 沿用项目的中文标点断行。

SOURCE = ROOT / "中文译稿/00_序章.md"
OUTPUT = ROOT / "tmp/第二十三卷 帝国的昭和 序章试读.pdf"
WIDTH, HEIGHT = 176 * mm, 250 * mm
MARGIN = 18 * mm
TEXT_WIDTH = WIDTH - 2 * MARGIN - 12
ACCENT = colors.HexColor("#713d32")
INK = colors.HexColor("#292624")
ANCHOR = re.compile(r'<a id="pdf-\d+"></a><!--[^>]*-->')

def style(name, size, leading, font="Song", **kwargs):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          textColor=INK, wordWrap="CJK", **kwargs)

def data_table(block):
    rows = [[s.strip() for s in line.strip("|").split("|")] for line in block.splitlines()]
    header, values = rows[0], rows[2:]
    shares = ([.31, .25, .18, .13, .13] if len(header) == 5
              else [.25, .17, .17, .11, .09, .09, .12])
    widths = [s * TEXT_WIDTH for s in shares]
    column_label = style("表列", 9, 12, font="Hei", alignment=1)
    table = Table([[Paragraph(escape(s), column_label) for s in header], *values],
                  colWidths=widths, repeatRows=1, spaceAfter=4)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 1), (-1, -1), "Song"), ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK), ("LEADING", (0, 1), (-1, -1), 12),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ece6dd")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f6f3")]),
        ("LINEABOVE", (0, 0), (-1, 0), .7, ACCENT),
        ("LINEBELOW", (0, -1), (-1, -1), .6, ACCENT),
    ]))
    return table

def content():
    source = ANCHOR.sub("", SOURCE.read_text(encoding="utf-8"))
    blocks = iter(b.strip() for b in re.split(r"\n\s*\n", source) if b.strip())
    text = style("正文", 11.4, 18.5, firstLineIndent=22.8, spaceAfter=5)
    quote = style("原引", 10.9, 17.8, leftIndent=18, rightIndent=8, spaceAfter=6)
    title = style("章题", 21, 32, "Hei", spaceAfter=12, keepWithNext=True)
    heading = style("节题", 14.2, 22, "Hei", spaceBefore=8, spaceAfter=5, keepWithNext=True)
    table_title = style("表题", 11, 17, "Hei", spaceBefore=6, keepWithNext=True)
    note = style("图表注", 9.2, 14.5, spaceAfter=6)
    for block in blocks:
        if block.startswith("!["):
            src = re.fullmatch(r"!\[.*?\]\((.*?)\)", block).group(1)
            photo = Image(str(SOURCE.parent / src))
            photo._restrictSize(79 * mm, 84 * mm)
            yield KeepTogether([photo, Paragraph(escape(next(blocks)), note)])
        elif block.startswith("**"):
            yield Paragraph(escape(block.replace("**", "")), table_title)
        elif block.startswith("|"):
            yield data_table(block)
        elif block.startswith(("第7次调查", "据农林水产省")):
            yield Paragraph(escape(block), note)
        elif block.startswith("## "):
            yield Paragraph(escape(block[3:]), heading)
        elif block.startswith("# "):
            yield Paragraph(escape(block[2:]), title)
        elif block.startswith("> "):
            yield Paragraph(escape(block[2:]), quote)
        else:
            yield Paragraph(escape(block), text)

class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style.name in ("章题", "节题"):
            label = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(label, self.frame._y + item.height)
            self.canv.addOutlineEntry(label, label, int(item.style.name == "节题"))

def margins(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(ACCENT)
    canvas.setFont("Hei", 9)
    canvas.drawString(MARGIN, HEIGHT - 12 * mm, "讲谈社《日本的历史》　第二十三卷")
    canvas.drawRightString(WIDTH - MARGIN, HEIGHT - 12 * mm, "帝国的昭和")
    canvas.setStrokeColor(colors.HexColor("#d4c9c2"))
    canvas.line(MARGIN, HEIGHT - 15 * mm, WIDTH - MARGIN, HEIGHT - 15 * mm)
    canvas.setFont("Song", 9)
    canvas.drawString(MARGIN, 11 * mm, "有马学　｜　序章试读　·　原书第 7—24 页")
    canvas.drawRightString(WIDTH - MARGIN, 11 * mm, str(doc.page))
    canvas.restoreState()

if __name__ == "__main__":
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    for name, filename in [("Song", "simsun.ttc"), ("Hei", "msyhbd.ttc")]:
        pdfmetrics.registerFont(TTFont(name, str(fonts / filename), subfontIndex=0))
    OUTPUT.parent.mkdir(exist_ok=True)
    book = Reader(str(OUTPUT), pagesize=(WIDTH, HEIGHT), leftMargin=MARGIN, rightMargin=MARGIN,
                  topMargin=19 * mm, bottomMargin=18 * mm, author="有马学",
                  title="帝国的昭和 · 序章试读")
    book.build(list(content()), onFirstPage=margins, onLaterPages=margins)
    print(OUTPUT)
