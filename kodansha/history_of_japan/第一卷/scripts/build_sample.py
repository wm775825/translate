"""从日常维护的中文稿排印改订前言和第一章开篇试读。"""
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
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[2] / "cambridge_history/china/scripts"))
import volume15_typography  # 复用项目的中文换行规则。

OUT = ROOT / "tmp/第一卷 绳文生活志 改订前言与第一章开篇试读.pdf"
SOURCES = ["00_改订前言.md", "01_探寻列岛最古老的文化.md"]
WIDTH, HEIGHT = 176 * mm, 250 * mm
MARGIN = 19 * mm
ANCHOR = re.compile(r'<a id="pdf-\d+"></a><!--[^>]*-->')
INK = colors.HexColor("#272622")
ACCENT = colors.HexColor("#715239")


def style(name, font, size, leading, **options):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          wordWrap="CJK", textColor=INK, **options)


TITLE = style("章", "Hei", 19, 27, spaceAfter=10, keepWithNext=True)
SECTION = style("节", "Hei", 14, 21, spaceBefore=6, spaceAfter=6, keepWithNext=True)
SUB = style("小题", "Hei", 12, 18, spaceBefore=5, spaceAfter=5, keepWithNext=True)
BODY = style("正文", "Song", 11.5, 18.5, firstLineIndent=23, spaceAfter=5, allowWidows=0)
CAPTION = style("图题", "Song", 9.4, 15, spaceAfter=6)


def paragraph(s, fmt):
    font = pdfmetrics.getFont(fmt.fontName)
    missing = {c for c in s if not c.isspace() and not font.face.charToGlyph.get(ord(c))}
    if missing:
        raise ValueError(f"{fmt.fontName} 缺字 {missing}")
    return Paragraph(escape(s), fmt)


def chapter(path):
    s = ANCHOR.sub("", path.read_text(encoding="utf-8"))
    # 第一章继续翻译后，已交付的试读仍止于第一个小题。
    if path.name == SOURCES[1]:
        sections = re.split(r"(?m)^### ", s, maxsplit=2)
        s = "### ".join(sections[:2])
    blocks = iter(filter(None, (b.strip() for b in re.split(r"\n\s*\n", s))))
    for b in blocks:
        if b.startswith("#"):
            mark, label = b.split(" ", 1)
            yield paragraph(label, [TITLE, SECTION, SUB][len(mark) - 1])
        elif b.startswith("!["):
            location = re.fullmatch(r"!\[.*?\]\((.+)\)", b).group(1)
            img = Image(str(path.parent / location))
            img._restrictSize(WIDTH - 2 * MARGIN - 12, 86 * mm)
            yield KeepTogether([img, paragraph(next(blocks), CAPTION)])
        else:
            yield paragraph(b, BODY)


class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style in (TITLE, SECTION, SUB):
            label = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(label, self.frame._y + item.height)
            self.canv.addOutlineEntry(label, label, (TITLE, SECTION, SUB).index(item.style))


def running(canvas, doc):
    canvas.setFillColor(ACCENT)
    canvas.setFont("Hei", 9)
    canvas.drawString(MARGIN, HEIGHT - 12 * mm, "讲谈社《日本的历史》　第01卷")
    canvas.drawRightString(WIDTH - MARGIN, HEIGHT - 12 * mm, "绳文生活志　改订版")
    canvas.setStrokeColor(colors.HexColor("#cabfb0"))
    canvas.line(MARGIN, HEIGHT - 15 * mm, WIDTH - MARGIN, HEIGHT - 15 * mm)
    canvas.setFont("Song", 9)
    canvas.drawString(MARGIN, 11 * mm, "冈村道雄　｜　改订前言与第一章开篇　·　阶段试读")
    canvas.drawRightString(WIDTH - MARGIN, 11 * mm, str(doc.page))


if __name__ == "__main__":
    for name, filename in [("Song", "simsun.ttc"), ("Hei", "msyhbd.ttc")]:
        pdfmetrics.registerFont(TTFont(name, str(Path(os.environ["WINDIR"]) / "Fonts" / filename)))
    OUT.parent.mkdir(exist_ok=True)
    book = Reader(str(OUT), pagesize=(WIDTH, HEIGHT), leftMargin=MARGIN, rightMargin=MARGIN,
                  topMargin=19 * mm, bottomMargin=18 * mm, author="冈村道雄",
                  title="绳文生活志　改订前言与第一章开篇（阶段试读）")
    items = list(chapter(ROOT / "中文译稿" / SOURCES[0]))
    items.append(PageBreak())
    items.extend(chapter(ROOT / "中文译稿" / SOURCES[1]))
    book.build(items, onFirstPage=running, onLaterPages=running)
