"""从第一章维护稿排印第一节阶段试读，写入本卷 tmp。"""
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
sys.path.insert(0, str(ROOT.parents[2] / 'cambridge_history/china/scripts'))
import volume15_typography  # 项目中文标点与西文断行规则。

SOURCE = ROOT / '中文译稿/01_十三世纪中叶的镰仓.md'
OUT = ROOT / 'tmp/第十卷 蒙古袭来与德政令 第一章第一节试读.pdf'
W, H = 176 * mm, 250 * mm
MARGIN = 18 * mm
WIDTH = W - 2 * MARGIN - 12
INK = colors.HexColor('#252b2b')
ACCENT = colors.HexColor('#704c36')
ANCHOR = re.compile(r'<a id="pdf-\d+"></a><!--[^>]*-->')

def style(name, font, size, leading, **kwargs):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          textColor=INK, wordWrap='CJK', **kwargs)

TITLE = style('章', 'Hei', 20, 28, spaceAfter=8, keepWithNext=True)
SECTION = style('节', 'Hei', 15, 22, spaceAfter=6, keepWithNext=True)
SUB = style('小题', 'Hei', 12.5, 18, spaceBefore=6, spaceAfter=5, keepWithNext=True)
BODY = style('正文', 'Song', 11.5, 18, firstLineIndent=23, spaceAfter=5, allowWidows=0)
SMALL = style('图题', 'Song', 9.2, 14.5, spaceAfter=6)
CELL = style('表格', 'Song', 9.5, 14)

def paragraph(value, fmt):
    font = pdfmetrics.getFont(fmt.fontName)
    for c in set(value):
        if c.strip() and not font.face.charToGlyph.get(ord(c)):
            raise ValueError(f'{fmt.fontName} 缺字 {c!r}')
    return Paragraph(escape(value), fmt)

def blocks():
    chapter = ANCHOR.sub('', SOURCE.read_text(encoding='utf-8'))
    chapter = re.split(r'^## 第二节\s', chapter, maxsplit=1, flags=re.M)[0]
    items = iter(filter(None, (s.strip() for s in re.split(r'\n\s*\n', chapter))))
    for item in items:
        if item.startswith('#'):
            mark, label = item.split(' ', 1)
            yield paragraph(label, [TITLE, SECTION, SUB][len(mark) - 1])
        elif item.startswith('!['):
            path = re.fullmatch(r'!\[.*?\]\((.*?)\)', item).group(1)
            img = Image(str(SOURCE.parent / path))
            img._restrictSize(WIDTH, (104 if path.endswith('map.jpg') else 59) * mm)
            yield KeepTogether([img, paragraph(next(items), SMALL)])
        elif item.startswith('|'):
            rows = [line.strip('|').split('|') for line in item.splitlines()
                    if not re.fullmatch(r'[| :\-]+', line)]
            table = Table([[paragraph(s.strip(), CELL) for s in row] for row in rows],
                          colWidths=[WIDTH * .17, WIDTH * .83], repeatRows=1)
            table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#ece9e3')),
                                       ('VALIGN', (0,0), (-1,-1), 'TOP'),
                                       ('LINEBELOW', (0,-1), (-1,-1), .5, ACCENT)]))
            table.spaceAfter = 8
            yield table
        else:
            yield paragraph(item, SMALL if item.startswith('〔图中地名〕') else BODY)

class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style in (TITLE, SECTION, SUB):
            label = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(label, self.frame._y + item.height)
            self.canv.addOutlineEntry(label, label, (TITLE, SECTION, SUB).index(item.style))

def running(canvas, doc):
    canvas.setFillColor(ACCENT)
    canvas.setFont('Hei', 9)
    canvas.drawString(MARGIN, H-12*mm, '讲谈社《日本的历史》　第十卷')
    canvas.drawRightString(W-MARGIN, H-12*mm, '蒙古袭来与德政令')
    canvas.setStrokeColor(colors.HexColor('#c8bdb2'))
    canvas.line(MARGIN, H-15*mm, W-MARGIN, H-15*mm)
    canvas.setFont('Song', 9)
    canvas.drawString(MARGIN, 11*mm, '笕雅博　｜　第一章第一节　·　阶段试读')
    canvas.drawRightString(W-MARGIN, 11*mm, str(doc.page))

if __name__ == '__main__':
    for font, file in [('Song','simsun.ttc'), ('Hei','msyhbd.ttc')]:
        pdfmetrics.registerFont(TTFont(font, str(Path(os.environ['WINDIR'])/'Fonts'/file)))
    OUT.parent.mkdir(exist_ok=True)
    doc = Reader(str(OUT), pagesize=(W,H), leftMargin=MARGIN, rightMargin=MARGIN,
                 topMargin=19*mm, bottomMargin=18*mm, author='笕雅博',
                 title='蒙古袭来与德政令 · 第一章第一节（阶段试读）')
    doc.build(list(blocks()), onFirstPage=running, onLaterPages=running)
