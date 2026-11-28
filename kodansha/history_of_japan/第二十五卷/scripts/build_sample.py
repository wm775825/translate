"""排印前言、第一章引言及第一节；读取分篇维护稿，试读写入本卷 tmp。"""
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
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[2] / 'cambridge_history/china/scripts'))
import volume15_typography  # 项目中文标点、西文和上标的断行规则。

OUT = ROOT / 'tmp/第二十五卷 日本何去何从 前言与第一章第一节试读.pdf'
PREFACE = ROOT / '中文译稿/前言_比屋根照夫.md'
CHAPTER = ROOT / '中文译稿/01_讲述20世纪.md'
W, H = 176 * mm, 250 * mm
MARGIN = 18 * mm
FRAME = W - 2 * MARGIN - 12
ACCENT = colors.HexColor('#49605c')
INK = colors.HexColor('#242824')
NOTE = re.compile(r'\[\^ch1-(\d+)\]')
DEFINITION = re.compile(r'^\[\^ch1-(\d+)\]: (.+)$', re.M)
ANCHOR = re.compile(r'<a id="pdf-\d+"></a>|<!--.*?-->', re.S)


def style(name, font, size, leading, **kwargs):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                          textColor=INK, wordWrap='CJK', **kwargs)


TITLE = style('章题', 'Hei', 20, 27, keepWithNext=1, spaceAfter=9)
SECTION = style('节题', 'Hei', 16, 23, keepWithNext=1, spaceBefore=7, spaceAfter=6)
SUB = style('小标题', 'Hei', 12, 19, keepWithNext=1, spaceBefore=5, spaceAfter=5)
BODY = style('正文', 'Song', 11, 17.2, firstLineIndent=22, spaceAfter=5, allowWidows=0)
BYLINE = style('署名', 'Song', 10, 16, keepWithNext=1, spaceAfter=12)
SMALL = style('图说', 'Song', 9, 14, spaceBefore=3, spaceAfter=7)
BIB = style('原注', 'Song', 9.5, 14.8, leftIndent=19, firstLineIndent=-19, spaceAfter=6)


def rich(text, font='Song'):
    pieces = []
    for char in text:
        face = font if pdfmetrics.getFont(font).face.charToGlyph.get(ord(char)) else 'Japanese'
        if not pdfmetrics.getFont(face).face.charToGlyph.get(ord(char)):
            raise ValueError(f'字体缺字 {char} U+{ord(char):04X}')
        if pieces and pieces[-1][0] == face:
            pieces[-1][1].append(char)
        else:
            pieces.append((face, [char]))
    return ''.join(f'<font name="{f}">{escape("".join(chars))}</font>' for f, chars in pieces)


def cited(text):
    pieces = NOTE.split(text)
    for i in range(1, len(pieces), 2):
        n = pieces[i]
        pieces[i] = (f'<a name="ref-{n}"/><super><link href="#note-{n}" '
                     f'color="#34564e">{n}</link></super>')
    return ''.join(piece if i % 2 else rich(piece) for i, piece in enumerate(pieces))


def article(text):
    blocks = ANCHOR.sub('', text).strip().split('\n\n')
    blocks = iter(block.strip() for block in blocks if block.strip())
    for block in blocks:
        if block.startswith('#'):
            marks, heading = block.split(' ', 1)
            yield Paragraph(rich(heading, 'Hei'), [TITLE, SECTION, SUB][len(marks)-1])
        elif block.startswith('!['):
            path = re.fullmatch(r'!\[.*?\]\((.+)\)', block).group(1)
            img = Image(str(CHAPTER.parent / path))
            img._restrictSize(FRAME * .83, 69 * mm)
            caption = next(blocks)
            assert caption.startswith('图　')
            yield KeepTogether([img, Paragraph(rich(caption), SMALL)])
        elif block == '比屋根照夫' or block.endswith('译成日文'):
            yield Paragraph(rich(block), BYLINE)
        else:
            yield Paragraph(cited(block), BODY)


class Reader(SimpleDocTemplate):
    def afterFlowable(self, item):
        if isinstance(item, Paragraph) and item.style in (TITLE, SECTION, SUB):
            title = item.getPlainText()
            self.canv.bookmarkHorizontalAbsolute(title, self.frame._y + item.height)
            self.canv.addOutlineEntry(title, title, 0 if item.style is TITLE else 1)


def running(canvas, doc):
    canvas.setFillColor(ACCENT)
    canvas.setFont('Hei', 9)
    canvas.drawString(MARGIN, H - 12 * mm, '讲谈社《日本的历史》　第二十五卷')
    canvas.drawRightString(W - MARGIN, H - 12 * mm, '日本何去何从')
    canvas.setStrokeColor(colors.HexColor('#c3ceca'))
    canvas.line(MARGIN, H - 15 * mm, W - MARGIN, H - 15 * mm)
    canvas.setFont('Song', 9)
    canvas.drawString(MARGIN, 11 * mm, '前言与第一章第一节　·　阶段试读')
    canvas.drawRightString(W - MARGIN, 11 * mm, str(doc.page))


def main():
    for font, filename in [('Song','simsun.ttc'), ('Hei','msyhbd.ttc'), ('Japanese','msgothic.ttc')]:
        pdfmetrics.registerFont(TTFont(font, str(Path(os.environ['WINDIR'])/'Fonts'/filename)))
    chapter = CHAPTER.read_text(encoding='utf-8')
    notes = dict(DEFINITION.findall(chapter))
    body = DEFINITION.sub('', chapter).split('\n## 2　', 1)[0]
    numbers = NOTE.findall(body)
    assert numbers == [str(i) for i in range(1, 14)] and all(i in notes for i in numbers)
    flow = [*article(PREFACE.read_text(encoding='utf-8')), PageBreak(), *article(body),
            PageBreak(), Paragraph('第一章原注', TITLE)]
    for n in numbers:
        label = f'<a name="note-{n}"/><link href="#ref-{n}" color="#34564e">〔{n}〕</link>'
        flow.append(Paragraph(label + rich(notes[n]), BIB))
    OUT.parent.mkdir(exist_ok=True)
    doc = Reader(str(OUT), pagesize=(W, H), leftMargin=MARGIN, rightMargin=MARGIN,
                 topMargin=19*mm, bottomMargin=18*mm, title='日本何去何从 · 前言与第一章第一节试读')
    doc.build(flow, onFirstPage=running, onLaterPages=running)
    print(OUT)


if __name__ == '__main__':
    main()
