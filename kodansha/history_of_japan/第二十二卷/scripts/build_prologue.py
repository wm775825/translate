"""排印第二十二卷序章的阶段试读，输入为分章维护稿。"""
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
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Table, TableStyle

VOLUME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VOLUME.parents[2] / "cambridge_history/china/scripts"))
import volume15_typography  # 采用项目中文标点断行规则。

SOURCE = VOLUME / "中文译稿/00_序章.md"
OUTPUT = VOLUME / "tmp/第二十二卷 政党政治与天皇 序章试读.pdf"
W, H = 176 * mm, 250 * mm
MARGIN = 19 * mm
INK = colors.HexColor("#252b2b")
ACCENT = colors.HexColor("#753e31")
ANCHOR = re.compile(r'<a id="pdf-\d+"></a><!--.*?-->')

def fmt(name, size, leading, font="Song", **options):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          wordWrap="CJK", textColor=INK, **options)

def blocks():
    text = ANCHOR.sub("", SOURCE.read_text(encoding="utf-8"))
    items = iter(part.strip() for part in re.split(r"\n\s*\n", text) if part.strip())
    body = fmt("正文", 12, 20, firstLineIndent=24, spaceAfter=6)
    title = fmt("章题", 21, 32, "Hei", keepWithNext=True, spaceAfter=9)
    heading = fmt("节题", 14, 22, "Hei", keepWithNext=True, spaceBefore=8, spaceAfter=4)
    quote = fmt("原引", 11, 18, leftIndent=19, rightIndent=11, spaceBefore=3, spaceAfter=8)
    caption = fmt("图注", 10, 15)
    for item in items:
        if item.startswith("!["):
            path = re.fullmatch(r"!\[.*?\]\((.*?)\)", item).group(1)
            photo = Image(str(SOURCE.parent / path))
            photo._restrictSize(48 * mm, 45 * mm)
            legend = Paragraph(escape(next(items)), caption)
            row = Table([[photo, legend]], colWidths=[51 * mm, 72 * mm])
            row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            row.spaceAfter = 7
            yield row
        elif item.startswith("## "):
            yield Paragraph(escape(item[3:]), heading)
        elif item.startswith("# "):
            yield Paragraph(escape(item[2:]), title)
        elif item.startswith("> "):
            yield Paragraph(escape(item[2:]), quote)
        else:
            yield Paragraph(escape(item), body)

class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style.name in ("章题", "节题"):
            label = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(label, self.frame._y + item.height)
            self.canv.addOutlineEntry(label, label, int(item.style.name == "节题"))

def margins(canvas, doc):
    canvas.setFillColor(ACCENT)
    canvas.setFont("Hei", 9)
    canvas.drawString(MARGIN, H - 12 * mm, "讲谈社《日本的历史》　第二十二卷")
    canvas.drawRightString(W - MARGIN, H - 12 * mm, "政党政治与天皇")
    canvas.setStrokeColor(colors.HexColor("#d4c9c2"))
    canvas.line(MARGIN, H - 15 * mm, W - MARGIN, H - 15 * mm)
    canvas.setFont("Song", 9)
    canvas.drawString(MARGIN, 11 * mm, "伊藤之雄　｜　序章阶段译稿　·　原书第 7—22 页")
    canvas.drawRightString(W - MARGIN, 11 * mm, str(doc.page))

if __name__ == "__main__":
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    for name, file in [("Song", "simsun.ttc"), ("Hei", "msyhbd.ttc")]:
        pdfmetrics.registerFont(TTFont(name, str(fonts / file), subfontIndex=0))
    OUTPUT.parent.mkdir(exist_ok=True)
    doc = Reader(str(OUTPUT), pagesize=(W, H), leftMargin=MARGIN, rightMargin=MARGIN,
                 topMargin=20 * mm, bottomMargin=19 * mm, author="伊藤之雄（著）",
                 title="政党政治与天皇 · 序章（阶段译稿）")
    doc.build(list(blocks()), onFirstPage=margins, onLaterPages=margins)
    print(OUTPUT)
