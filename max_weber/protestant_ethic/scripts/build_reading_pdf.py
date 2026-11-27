"""Build the Chinese reading edition directly from the maintained whole-book Markdown."""
import collections
import hashlib
import html
import json
import os
import re
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfdoc, pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (BaseDocTemplate, Frame, PageBreak, PageTemplate,
                                Paragraph, Spacer, Image, Table, TableStyle)
import pdf_typography  # Project CJK line breaking and raised note references.

ROOT = Path(__file__).resolve().parents[1]
TITLE = '新教伦理与资本主义精神'
SOURCE = ROOT / (TITLE + '_中文终校稿.md')
OUT = ROOT / 'tmp/pdfs' / (TITLE + '（中文校订版）.pdf')
MANIFEST = ROOT / 'reports/PDF构建清单.json'
WIDTH, HEIGHT = 176*mm, 250*mm
MARGIN = 19*mm
BODY_WIDTH = WIDTH - 2*MARGIN
BOTTOM, TOP = 21*mm, HEIGHT-23*mm
INK, FADED, BLUE = '#263847', '#526675', '#365a72'
SECTIONS = {
    '目录': 'contents', '导言': 'preface', 'I. 问题': 'part-one',
    '1. 教派与社会分层': 'confessions', '2. 资本主义“精神”': 'spirit',
    '3. 路德的天职观念。研究任务': 'luther', 'II. 禁欲主义新教的职业伦理': 'part-two',
    '1. 入世禁欲主义的宗教基础': 'foundations', '2. 禁欲主义与资本主义精神': 'asceticism',
    '索引': 'index',
}
NOTE_PAGES = {10,16,17,18,19,34,35,36,37,38,39,40}
FONTS = {'Song':'simsun.ttc','Hei':'simhei.ttf','Kai':'simkai.ttf',
         'Latin':'times.ttf','LatinB':'timesbd.ttf','Greek':'arial.ttf','Symbols':'seguisym.ttf'}
COVERAGE = {}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def runs(text, face='Song'):
    parts, buf, previous = [], [], None
    for ch in text:
        latin = ord(ch)<0x2e80 and ch not in '，。；：！？、（）《》【】“”‘’—…'
        preferred = ('LatinB' if face=='Hei' else 'Latin') if latin else face
        font = next((f for f in (preferred,face,'Song','Latin','Greek','Symbols') if ord(ch) in COVERAGE[f]),None)
        if font is None:
            raise ValueError(f'No glyph for {ch!r}')
        if font != previous and buf:
            parts.append(f'<font name="{previous}">{html.escape("".join(buf))}</font>')
            buf = []
        buf.append(ch)
        previous = font
    if buf:
        parts.append(f'<font name="{previous}">{html.escape("".join(buf))}</font>')
    return ''.join(parts)

def load_pages():
    intro = SOURCE.read_text('utf8')
    segments = re.split(r'^## Seite (\d+)[ \t]*$',intro,flags=re.M)
    pages = {int(n):re.sub('^'+n+r'(?:\s+|$)','',s.strip()).strip()
             for n,s in zip(segments[1::2],segments[2::2])}
    assert list(pages)==list(range(1,97))
    return pages

def marked_pages(pages):
    """Replace existing note numbers with layout tokens; preserve the underlying text."""
    mapping = json.loads((ROOT/'data/原注定位.json').read_text('utf8'))
    if sha(ROOT/(TITLE+'.pdf')) != mapping['source_sha256']:
        raise ValueError('Source edition and note mapping do not match')
    edits = collections.defaultdict(list)
    for label,locations in mapping['notes'].items():
        for kind,info in locations.items():
            page = info['chinese_seite']
            content = pages[page]
            target = info.get('context',label)
            rx = re.escape(target) if target!=label else r'(?<!\d)'+label+r'(?!\d)'
            matches = list(re.finditer(rx,content))
            if len(matches)!=1:
                raise ValueError(f'Seite {page}, {kind} {label}: ambiguous location')
            off = matches[0].start() + (target.index(label) if target!=label else 0)
            code = 'D' if kind=='definition' else 'R'
            edits[page].append((off,label,'{'+code+label+'}'))
    result = pages.copy()
    for page,items in edits.items():
        t = result[page]
        for off,label,token in sorted(items,reverse=True):
            if t[off:off+len(label)]!=label:
                raise ValueError(f'Seite {page}, {label}: offset changed')
            t = t[:off]+token+t[off+len(label):]
        result[page] = t
    return result

def markup(t, face='Song'):
    parts = []
    for s in re.split(r'(\{[RDP]\d+\})',t):
        marker = re.fullmatch(r'\{([RDP])(\d+)\}',s)
        if not marker:
            parts.append(runs(s,face))
            continue
        kind,n = marker.groups()
        if kind=='P':
            parts.append(f'<a name="seite-{n}"/>')
        elif kind=='D':
            parts.append(f'<a name="note-{n}"/><link href="#ref-{n}" color="{BLUE}"><b>{n}</b></link>')
        elif int(n)<=58:
            parts.append(f'<a name="ref-{n}"/><super><link href="#note-{n}" color="{BLUE}">{n}</link></super>')
        else:
            parts.append(f'<super>{n}</super>')
    return ''.join(parts)

def sty(name,face='Song',size=10.5,leading=17.5,**kw):
    return ParagraphStyle(name,fontName=face,fontSize=size,leading=leading,textColor=colors.HexColor(INK),
                          wordWrap='CJK',alignment=TA_LEFT,allowWidows=0,allowOrphans=0,**kw)

ST = {
    'body':sty('body',spaceAfter=7), 'note':sty('note',size=9.6,leading=15.8,spaceAfter=6),
    'quote':sty('quote','Kai',10,17,leftIndent=14,rightIndent=10,spaceAfter=7),
    'index':sty('index',size=9.7,leading=15,spaceAfter=2),
    'heading':sty('heading','Hei',16,23,spaceAfter=11,spaceBefore=9,keepWithNext=True),
    'sub':sty('sub','Hei',12.5,20,spaceBefore=8,spaceAfter=6,keepWithNext=True),
    'cover':sty('cover','Hei',26,43,spaceAfter=12),
    'caption':sty('caption',size=9,leading=14,spaceAfter=8),
    'toc':sty('toc',size=11,leading=20,spaceAfter=2),
}
def para(t,style='body'):
    return Paragraph(runs(t,ST[style].fontName),ST[style])

class EditionCanvas(Canvas):
    def save(self):
        self.addOutlineEntry('阅读说明','reading',0)
        for name,key in SECTIONS.items():
            level = 1 if name[:2] in ('1.','2.','3.') else 0
            self.addOutlineEntry(name,key,level)
        self.addOutlineEntry('底本页定位','seite-1',0,closed=True)
        for n in range(1,97):
            self.addOutlineEntry(f'Seite {n}',f'seite-{n}',1)
        entries = []
        for key,dest in sorted(self._destinations.items()):
            entries.extend([pdfdoc.PDFString(key),dest])
        self._doc.Catalog.Names = pdfdoc.PDFDictionary({'Dests':pdfdoc.PDFDictionary({'Names':pdfdoc.PDFArray(entries)})})
        super().save()

def footer(canvas,doc):
    if doc.page==1:
        return
    canvas.saveState()
    canvas.setFillColor(colors.HexColor(FADED))
    canvas.setStrokeColor(colors.HexColor('#d6dee2'))
    canvas.setLineWidth(.45)
    canvas.line(MARGIN,HEIGHT-16*mm,WIDTH-MARGIN,HEIGHT-16*mm)
    canvas.setFont('Song',8)
    canvas.drawString(MARGIN,HEIGHT-13*mm,TITLE)
    canvas.setFont('Latin',9)
    canvas.drawCentredString(WIDTH/2,11*mm,str(doc.page))
    canvas.restoreState()

def make_table(rows):
    texts = [[para(v,'caption') for v in row] for row in rows]
    widths = [BODY_WIDTH*.49]+[BODY_WIDTH*.17]*3
    table = Table(texts,colWidths=widths,repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),
                   ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e6edef')),
                   ('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor(FADED)),
                   ('LINEBELOW',(0,-1),(-1,-1),.5,colors.HexColor(FADED)),
                   ('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
    return table

def blocks(pages):
    result = []
    for n,t in pages.items():
        prefix = '{P'+str(n)+'}'
        for line in t.splitlines():
            s = line.strip()
            if not s or re.match(r'^\|\s*:?-{3,}',s):
                continue
            if s.startswith('|'):
                if not result or result[-1][0]!='table':
                    result.append(('table',[]))
                result[-1][1].append([v.strip() for v in s.strip('|').split('|')])
                continue
            s = s.replace('**','')
            style = 'quote' if s.startswith('>') else 'index' if n>=94 else 'note' if n in NOTE_PAGES else 'body'
            if s in SECTIONS:
                style = 'heading'
            elif n==1:
                style = 'toc' if re.match(r'^(?:I{1,2}|[123])\. ',s) else 'caption'
                if s.startswith('!['):
                    style = 'image'
            if style=='quote':
                s = s.removeprefix('>').strip()
            if style=='note':
                # Multiple notes were placed on a single line in the imported Markdown.
                parts = re.split(r'(?=\{D\d+\})',s)
            else:
                parts = [s]
            for bit in parts:
                if not bit:
                    continue
                if prefix and result and result[-1][0]==style and style in ('body','note') and not bit.startswith('{D'):
                    old = result[-1][1]
                    if old[-1] not in '。！？；：”》.!?）':
                        result[-1] = (style,old+prefix+bit)
                        prefix = ''
                        continue
                result.append((style,prefix+bit))
                prefix = ''
        assert not prefix, n
    return result

def story(pages,folio):
    items = [Spacer(1,38*mm),para(TITLE,'cover'),para('Die protestantische Ethik und der Geist des Kapitalismus','toc'),
             Spacer(1,14*mm),para('马克斯·韦伯','sub'),Spacer(1,26*mm),para('中文校订版','caption'),PageBreak(),
             Paragraph('<a name="reading"/>'+runs('阅读说明','Hei'),ST['heading'])]
    for t in [
        '本书据标为2006年3月的德文电子本译校。下文保留韦伯论述中的历史时点。目录沿用底本的篇章顺序，书签中的 Seite 对应德文电子本的96个物理页。',
        '电子底本附有第1至58条原注。点击这些注号可到达注文本，再点注首编号可返回正文。第59号以后，底本只保留呼应号，未收入相应注文本。连续编号中的第78号在底本正文也未见呼应。',
        '卷末索引保留底本词序和数字。其页码与本电子本的物理页并不完全对应，有些超过96；可通过词目检索正文。书中的“今日”“目前”等仍指作者论述的年代。',
    ]:
        items.append(para(t))
    items.append(PageBreak())
    for style,t in blocks(pages):
        if style=='image':
            match=re.fullmatch(r'(\{P\d+\})?!\[([^\]]+)\]\(([^)]+)\)',t)
            if not match:
                raise ValueError(t)
            anchor,label,path=match.groups()
            items.append(Paragraph(markup((anchor or '')+label,'Hei'),ST['sub']))
            picture=Image(str(ROOT/path),width=43*mm,height=43*mm*337/279)
            picture.hAlign='LEFT'
            items.extend([picture,Spacer(1,6)])
            continue
        if style=='table':
            items.extend([make_table(t),Spacer(1,6)])
            continue
        if style=='heading':
            label=re.sub(r'\{P\d+\}','',t)
            if label in ('导言','I. 问题','II. 禁欲主义新教的职业伦理','索引'):
                items.append(PageBreak())
            key=SECTIONS[label]
            fmt='sub' if label[:2] in ('1.','2.','3.') else 'heading'
            items.append(Paragraph(f'<a name="{key}"/>'+markup(t,'Hei'),ST[fmt]))
            if label=='目录':
                items.append(para('每项题名之后为底本页，右栏为中文阅读版页。','caption'))
            continue
        if style=='toc':
            label,original=t.rsplit(' ',1)
            key=SECTIONS[label]
            left=Paragraph(f'<link href="#{key}" color="{BLUE}">{runs(label+"  "+original)}</link>',ST['toc'])
            right=Paragraph(f'<para align="right"><link href="#{key}">{folio.get(key,"–")}</link></para>',ST['toc'])
            items.append(Table([[left,right]],colWidths=[BODY_WIDTH-42,42],style=[('VALIGN',(0,0),(-1,-1),'TOP')]))
            continue
        items.append(Paragraph(markup(t,ST[style].fontName),ST[style]))
    return items

def build():
    for name,file in FONTS.items():
        pdfmetrics.registerFont(TTFont(name,str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/file)))
        COVERAGE[name] = set(pdfmetrics.getFont(name).face.charToGlyph)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    pages=marked_pages(load_pages())
    folio={}
    for i in range(4):
        doc=BaseDocTemplate(str(OUT),pagesize=(WIDTH,HEIGHT),title=TITLE+'（中文校订版）',
                            author='马克斯·韦伯',pageCompression=1)
        frame=Frame(MARGIN,BOTTOM,BODY_WIDTH,TOP-BOTTOM,id='body',leftPadding=0,rightPadding=0,
                    topPadding=0,bottomPadding=0)
        doc.addPageTemplates(PageTemplate('reading',[frame],onPage=footer))
        doc.build(story(pages,folio),canvasmaker=EditionCanvas)
        reader=PdfReader(str(OUT))
        dests=reader.named_destinations
        dest_pages={k:reader.get_destination_page_number(v)+1 for k,v in dests.items()}
        updated={k:dest_pages[k] for k in SECTIONS.values()}
        if updated==folio:
            break
        folio=updated
    else:
        raise RuntimeError('Contents pagination did not stabilize')
    report={'pdf':OUT.relative_to(ROOT).as_posix(),'pages':len(reader.pages),'bytes':OUT.stat().st_size,
            'sha256':sha(OUT),'maintenance_source':SOURCE.name,'markdown_sha256':sha(SOURCE),
            'source_sha256':sha(ROOT/(TITLE+'.pdf')),'source_pages':{n:dest_pages[f'seite-{n}'] for n in pages},
            'sections':{t:folio[k] for t,k in SECTIONS.items()},'source_card_sha256':sha(ROOT/'data/原书第1页资料卡.png'),'layout_passes':i+1,'missing_glyphs':[]}
    MANIFEST.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(OUT,report['pages'],report['sha256'])

if __name__=='__main__':
    build()