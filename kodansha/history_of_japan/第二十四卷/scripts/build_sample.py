"""从第一章维护稿排印第一节试读，输出在本卷 tmp。"""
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
from reportlab.platypus import (
    Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[2] / 'cambridge_history/china/scripts'))
import volume15_typography  # 书系共用的中文标点和西文断行规则。

SOURCE = ROOT / '中文译稿/01_复兴时期的政党政治.md'
OUT = ROOT / 'tmp/第二十四卷 战后与高速增长的终结 第一章第一节试读.pdf'
W, H = 176 * mm, 250 * mm
MARGIN = 18 * mm
FRAME = W - 2 * MARGIN - 12
INK = colors.HexColor('#272923')
ACCENT = colors.HexColor('#53614b')
RULE = colors.HexColor('#c7c9bd')
ANCHOR = re.compile(r'<a id="pdf-\d+"></a><!--[^>]*-->')

def style(name, size, leading, font='Song', **options):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          textColor=INK, wordWrap='CJK', **options)

BODY = style('正文', 11, 16.5, firstLineIndent=22, spaceAfter=4, allowWidows=0)
TITLES = [
    style('章', 17, 23, 'Hei', spaceAfter=10, keepWithNext=True),
    style('节', 15, 21, 'Hei', spaceAfter=8, keepWithNext=True),
    style('小题', 12, 18, 'Hei', spaceBefore=6, spaceAfter=5, keepWithNext=True),
]
CAPTION = style('图注', 9, 13, spaceBefore=4, spaceAfter=7)
CELL = style('图例', 9, 12)
TABLE_HEAD = style('图例表头', 9, 12, 'Hei')

def legend(block):
    rows = [[c.strip() for c in line.strip('|').split('|')] for line in block.splitlines()]
    cells = [[Paragraph(escape(c), TABLE_HEAD if i == 0 else CELL) for c in row]
             for i, row in enumerate([rows[0], *rows[2:]])]
    table = Table(cells, colWidths=[FRAME * .29, FRAME * .71], repeatRows=1)
    table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e9ede4')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f6f1')]),
        ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LINEBELOW', (0, 0), (-1, 0), .5, ACCENT),
    ]))
    return table

def picture(markdown, width, height):
    path = re.fullmatch(r'!\[.*?\]\((.+)\)', markdown).group(1)
    photo = Image(str(SOURCE.parent / path))
    photo._restrictSize(width, height)
    return photo

def content():
    section = SOURCE.read_text(encoding='utf-8').split('\n## 2　', 1)[0]
    blocks = iter(b for b in ANCHOR.sub('', section).strip().split('\n\n') if b.strip())
    for block in blocks:
        if block.startswith('#'):
            marks, title = block.split(' ', 1)
            yield Paragraph(escape(title), TITLES[len(marks) - 1])
        elif block.startswith('![战后日本主要政党'):
            yield PageBreak()
            yield KeepTogether([picture(block, FRAME, 186 * mm),
                                Paragraph(escape(next(blocks)), CAPTION)])
            yield PageBreak()
        elif block.startswith('![东久迩稔彦]'):
            caption1, other, caption2 = next(blocks), next(blocks), next(blocks)
            photos = Table([[picture(block, FRAME * .45, 46 * mm),
                             picture(other, FRAME * .45, 46 * mm)],
                            [Paragraph(escape(caption1), CAPTION),
                             Paragraph(escape(caption2), CAPTION)]],
                           colWidths=[FRAME / 2] * 2)
            photos.setStyle(TableStyle([('VALIGN', (0, 0), (-1, 0), 'BOTTOM'),
                                        ('ALIGN', (0, 0), (-1, 0), 'CENTER'), ('VALIGN', (0, 1), (-1, 1), 'TOP')]))
            yield KeepTogether([photos])
        elif block.startswith('|'):
            yield legend(block)
        else:
            yield Paragraph(escape(block), BODY)

class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style in TITLES:
            title = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(title, self.frame._y + item.height)
            self.canv.addOutlineEntry(title, title, TITLES.index(item.style))

def margins(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(ACCENT)
    canvas.setFont('Hei', 9)
    canvas.drawString(MARGIN, H - 12 * mm, '讲谈社《日本的历史》　第二十四卷')
    canvas.drawRightString(W - MARGIN, H - 12 * mm, '战后与高速增长的终结')
    canvas.setStrokeColor(RULE)
    canvas.line(MARGIN, H - 15 * mm, W - MARGIN, H - 15 * mm)
    canvas.setFont('Song', 9)
    canvas.drawString(MARGIN, 11 * mm, '河野康子　｜　第一章第一节试读　·　原书第 7—18 页')
    canvas.drawRightString(W - MARGIN, 11 * mm, str(doc.page))
    canvas.restoreState()

if __name__ == '__main__':
    fonts = Path(os.environ['WINDIR']) / 'Fonts'
    for name, file in [('Song', 'simsun.ttc'), ('Hei', 'msyhbd.ttc')]:
        pdfmetrics.registerFont(TTFont(name, str(fonts / file), subfontIndex=0))
    OUT.parent.mkdir(exist_ok=True)
    doc = Reader(str(OUT), pagesize=(W, H), leftMargin=MARGIN, rightMargin=MARGIN,
                 topMargin=19 * mm, bottomMargin=18 * mm, author='河野康子',
                 title='战后与高速增长的终结 · 第一章第一节试读')
    doc.build(list(content()), onFirstPage=margins, onLaterPages=margins)
    print(OUT)
