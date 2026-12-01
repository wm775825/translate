"""从本卷中文分章定稿排印全书，在 tmp 中生成 PDF、合订稿和排版定位。"""
import hashlib
import json
import os
import re
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as Bitmap
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, NextPageTemplate, PageTemplate, Image, PageBreak, Paragraph,
                                Spacer, Table, TableStyle)

from build_sample import ACCENT, HEIGHT as H, INK, MARGIN, ROOT as VOLUME, WIDTH as W, style as fmt


def style(name, font="Song", size=11, leading=17, **options):
    return fmt(name, font, size, leading, **options)

SRC = VOLUME / "中文译稿"
FILES = [SRC / "卷首_书衣与致读者.md", SRC / "卷首_彩色图版.md", SRC / "00_改订前言.md",
         SRC / "卷首_目录与装帧.md", *sorted(SRC.glob("0[1-9]_*.md")), *sorted(SRC.glob("尾*.md"))]
STAGE = VOLUME / "tmp/整书排版"
NAME = "第一卷 绳文生活志 中文校订版"
ANCHOR = re.compile(r'<a id="([\w-]+)"></a>(?:<!--.*?-->)?')
LINK = re.compile(r'\[([^]]+)\]\(<?([^)]*?#([\w-]+))>?\)')
PICTURE = re.compile(r'!\[([^]]*)\]\(([^)]*)\)')
TOKEN = re.compile(ANCHOR.pattern + r'|' + LINK.pattern + r'|\*\*')
WIDTH = W - 2*MARGIN - 12
FONT_FILES = {"Song":"simsun.ttc", "Hei":"msyhbd.ttc", "Japanese":"msgothic.ttc",
              "ExtB":"simsunb.ttf", "ExtG":"SimsunExtG.ttf", "HK":"mingliub.ttc"}
fonts_used = {}


def fonts():
    root = Path(os.environ["WINDIR"]) / "Fonts"
    for name, filename in FONT_FILES.items():
        if (root / filename).exists():
            pdfmetrics.registerFont(TTFont(name, str(root / filename)))


@lru_cache(None)
def choose(character, face):
    for name in (face, "Song", "Japanese", "ExtB", "ExtG", "HK"):
        if name in pdfmetrics.getRegisteredFontNames() and pdfmetrics.getFont(name).face.charToGlyph.get(ord(character)):
            return name
    raise ValueError(f"缺字 {character!r} U+{ord(character):04X}")


def glyphs(value, face):
    runs = []
    for name, chars in groupby(value, lambda ch: choose(ch, face)):
        chunk = "".join(chars)
        fonts_used.setdefault(name,set()).update(chunk)
        runs.append(f'<font name="{name}">{escape(chunk)}</font>')
    return "".join(runs)


def anchor(key):
    return f'<onDraw name="anchor_here" label="{key}"/>'


def rich(value, face="Song"):
    parts, pos, bold = [], 0, False
    value = value.strip("*") if value.startswith("*") and value.endswith("*") and not value.startswith("**") else value
    for m in TOKEN.finditer(value):
        active = "Hei" if bold else face
        parts.append(glyphs(value[pos:m.start()], active))
        if m[1]:
            parts.append(anchor(m[1]))
        elif m[2]:
            parts.append(f'<link href="#{m[4]}" color="#734438">{glyphs(m[2], active)}</link>')
        else:
            bold = not bold
        pos = m.end()
    parts.append(glyphs(value[pos:], "Hei" if bold else face))
    return "".join(parts)


def textblock(value, fmt, pending=""):
    return Paragraph(pending + rich(value, fmt.fontName), fmt)


TITLE = style("chapter", "Hei", 21, 31, spaceAfter=13, keepWithNext=True)
SECTION = style("section", "Hei", 15, 23, spaceBefore=9, spaceAfter=5, keepWithNext=True)
SUB = style("sub", "Hei", 12, 18, spaceBefore=7, spaceAfter=3, keepWithNext=True)
BODY = style("body", size=11.5, leading=18.8, firstLineIndent=23, spaceAfter=5)
TIGHT = style("narrative", size=11.5, leading=18.45, firstLineIndent=23, spaceAfter=4.5)
QUOTE = style("quote", size=10.5, leading=17.4, leftIndent=16, rightIndent=11, spaceAfter=6)
SMALL = style("list", size=10.5, leading=16, spaceAfter=3)
BIB = style("bibliography", size=10.5, leading=15.5, spaceAfter=2)
INDEX = style("index", size=10.5, leading=16, leftIndent=16, firstLineIndent=-16, spaceAfter=2)
CAP = style("caption", size=9.5, leading=14.5, spaceBefore=3, spaceAfter=7)
CELL = style("cell", size=9, leading=13)
TOC = style("toc", size=12, leading=18)


def table_rows(block):
    return [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in block.splitlines() if not re.fullmatch(r'[ |:\-]+',line)]


def grid(block, pending):
    raw = table_rows(block)
    cells = [[textblock(c, CELL, pending if (i,j)==(0,0) else "")
              for j,c in enumerate(row)] for i,row in enumerate(raw)]
    n = len(raw[0])
    if n == 4:
        fractions = (.09, .27, .27, .37)
    elif n == 2:
        fractions = (.84, .16)
    else:
        raise ValueError(f"未定义的表格 {raw[0]}")
    obj = Table(cells, colWidths=[WIDTH*x for x in fractions], repeatRows=1)
    obj.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e7ebe7")),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, colors.HexColor("#f6f7f5")]),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LINEBELOW",(0,-1),(-1,-1),.45,INK),
            ("LEFTPADDING",(0,0),(-1,-1),3),("RIGHTPADDING",(0,0),(-1,-1),3)]))
    obj.spaceAfter = 5
    return obj


def publication_text(path):
    raw = path.read_text(encoding="utf-8-sig")
    return raw.strip()


def blocks(path):
    raw = re.sub(r"<!--(?! PDF page).*?-->", "", publication_text(path), flags=re.S)
    return re.split(r'\n\s*\n',raw.strip())


def figure_label(alt):
    return ""


def chapter(path, ix):
    seq = blocks(path)
    pending, i, sub = "", 0, 0
    has_title = False
    while i < len(seq):
        b = seq[i].strip()
        i += 1
        if ANCHOR.sub("",b).strip() == "":
            pending += "".join(anchor(m[1]) for m in ANCHOR.finditer(b))
            continue
        heading = re.match(r'^(#{1,4}) (.*)$',b)
        fig = PICTURE.fullmatch(b)
        if heading:
            level = len(heading[1])
            key = f"part-{ix}" if level == 1 and not has_title else f"sec-{ix}-{sub}"
            has_title = True
            face = [TITLE, SECTION, SUB, SUB][level - 1]
            label = heading[2]
            if label == "下卷内容预告" and path.name.startswith("尾05_"):
                yield PageBreak()
            if level == 1 and "——" in label and pdfmetrics.stringWidth(label, "Hei", face.fontSize) > WIDTH:
                main, subtitle = label.split("——", 1)
                para = Paragraph(pending + anchor(key) + rich(main, "Hei") + "<br/>" + rich("——" + subtitle, "Hei"), face)
            else:
                para = textblock(label, face, pending + anchor(key))
            if level < 3:
                para.outline_data = (heading[2],key,level-1)
            sub += 1
            yield para
        elif fig:
            name = path.parent / fig[2]
            with Bitmap.open(name) as img:
                iw, ih = img.size
            # 宽幅图表、地图使用整个版心，肖像和普通图依图幅缩放。
            scan = int(re.match(r"p(\d+)", name.stem)[1])
            if scan in (13,14,15,16,17,18,19,20,372,373,374,375):
                height = 158 * mm
            else:
                height = (106 if iw >= ih or scan < 10 else 113) * mm
            if scan == 350:
                height = 77 * mm  # Keep the last paragraph of chapter eight on its closing page.
            factor = min(WIDTH / iw, height / ih, .84)
            pic = Image(str(name), width=iw*factor, height=ih*factor)
            pic.hAlign = "CENTER"
            pic.spaceBefore = 4
            if pending:
                mark = Paragraph(pending, style("anchor",size=1,leading=.1,keepWithNext=True))
                yield mark
            caption = figure_label(fig[1])
            if caption:
                pic.keepWithNext = True
            elif i < len(seq) and len(seq[i]) < 210 and not seq[i].startswith(("#","!","<a","|")):
                pic.keepWithNext = True
            yield pic
            if caption:
                yield textblock(caption,CAP)
        elif b.startswith("|"):
            if pending:
                yield Paragraph(pending, style("table-anchor",size=1,leading=.1,keepWithNext=True))
            yield grid(b,"")
        elif b == "***":
            yield Spacer(1, 4)
            continue
        elif b.startswith("- "):
            for j,line in enumerate(b.splitlines()):
                yield textblock(line.removeprefix("- "), BIB, pending if j == 0 else "")
        elif b.startswith(">"):
            lines = [s.lstrip("> ").strip() for s in b.splitlines()]
            yield Paragraph(pending+"<br/>".join(rich(line) for line in lines if line),QUOTE)
        else:
            fmt = (INDEX if path.stem.endswith("索引") else BIB if path.stem.endswith("参考文献") else SMALL if ix <= 1 else
                   CAP if b.startswith(("图　","〔译校","图左","图右","图中","图例")) else TIGHT if path.name.startswith("06_") else BODY)
            if i >= 2 and PICTURE.fullmatch(seq[i-2]) and len(b) < 210:
                fmt = CAP
            # 换行来自竖排分行、分栏或署名，保留原分组。
            yield Paragraph(pending + "<br/>".join(rich(s) for s in b.splitlines()),fmt)
        pending = ""
    if pending:
        yield Paragraph(pending,CAP)


class Reader(BaseDocTemplate):
    def afterFlowable(self, flowable):
        if hasattr(flowable, "outline_data"):
            self.canv.addOutlineEntry(*flowable.outline_data)


def page_frame(c, doc):
    def position(canv, kind, label):
        if label in doc.positions:
            raise ValueError(f"重复锚点 {label}")
        info = canv._curr_tx_info
        _, y = canv.absolutePosition(info["cur_x"],info["cur_y"])
        top = min(H,y+16)
        doc.positions[label] = [doc.page,round(top,3)]
        canv.bookmarkHorizontalAbsolute(label,top,left=0)
    c.setNamedCB("anchor_here", position)
    if doc.page > 1:
        c.setFillColor(ACCENT)
        c.setFont("Hei",8.5)
        c.drawString(MARGIN,H-12*mm,"讲谈社《日本的历史》　第一卷")
        c.drawRightString(W-MARGIN,H-12*mm,"绳文生活志")
        c.setStrokeColor(colors.HexColor("#cdc1b8"))
        c.line(MARGIN,H-15*mm,W-MARGIN,H-15*mm)
    c.setFont("Song",9)
    c.setFillColor(INK)
    c.drawRightString(W-MARGIN,10*mm,str(doc.page))


def build(dest, titles, numbers):
    doc = Reader(str(dest) if isinstance(dest,Path) else dest, pagesize=(W,H), leftMargin=MARGIN,rightMargin=MARGIN,
                 topMargin=20*mm,bottomMargin=18*mm,title="绳文生活志 · 中文校订版",
                 author="冈村道雄")
    doc.positions = {}
    base = Frame(MARGIN, doc.bottomMargin, doc.width, doc.height, id="full")
    gap = 12
    cw = (doc.width-gap)/2
    columns = [Frame(MARGIN+i*(cw+gap),doc.bottomMargin,cw,doc.height,id=f"column-{i}") for i in range(2)]
    doc.addPageTemplates([PageTemplate("body",[base],onPage=page_frame),
                          PageTemplate("index",columns,onPage=page_frame)])
    cover_title = style("book", "Hei", 30, 48, spaceAfter=18)
    flow = [Spacer(1,54*mm),textblock("讲谈社《日本的历史》　第一卷",SECTION),
            Spacer(1,8*mm),textblock("绳文生活志",cover_title),textblock("冈村道雄　著",TOC),
            Spacer(1,25*mm),textblock("中文校订版",SMALL),textblock("据讲谈社二〇〇二年十一月改订版第一刷译出",SMALL),
            Spacer(1,8*mm),textblock("底本有六个印刷页未见独立扫描：67、130、178、218、304、368。卷首另有六个无印码扫描页，无法与原书第10—16页逐一对应。",CAP),
            PageBreak(),textblock("阅读目录",TITLE)]
    rows = []
    for ix,title in enumerate(titles):
        key = f"part-{ix}"
        num = str(numbers.get(key,[""])[0])
        rows.append([Paragraph(f'<link href="#{key}">{rich(title)}</link>',TOC),
                     Paragraph(f'<link href="#{key}">{num}</link>',style("num",size=11,leading=18,alignment=2))])
    t = Table(rows,colWidths=[WIDTH-42,42])
    t.setStyle(TableStyle([("LINEBELOW",(0,0),(-1,-1),.25,colors.HexColor("#dfd8d0")),
                           ("BOTTOMPADDING",(0,0),(-1,-1),2),("TOPPADDING",(0,0),(-1,-1),2)]))
    flow.extend([t,Spacer(1,8*mm),textblock("本页列中文阅读版页码。卷首原书目录和卷末索引列纸本页码，点击数字可跳至对应译文。引文式排版标示作者虚构的生活复原故事。书中研究判断、职衔和月报参观资料保留原刊时的表述。",SMALL)])
    for ix,path in enumerate(FILES):
        flow.extend([NextPageTemplate("index" if path.stem.endswith("索引") else "body"), PageBreak()])
        flow.extend(chapter(path,ix))
    doc.build(flow)
    return doc.positions


def main():
    rl_config.invariant = True
    rl_config.useA85 = False
    fonts()
    STAGE.mkdir(exist_ok=True,parents=True)
    titles = [next(b[2:] for b in blocks(f) if b.startswith("# ")) for f in FILES]
    titles[0] = "书衣、致读者和出版通知"
    titles[13] = "全国遗址图与年表"
    titles[16] = "版权页与丛书卷目"
    manuscript = "\n\n".join(publication_text(p).replace("../data/","data/") for p in FILES)
    manuscript = re.sub(r'\]\(<?[^()\n#]+\.md#([\w-]+)>?\)',r'](#\1)',manuscript)
    (STAGE/(NAME+".md")).write_text(manuscript+"\n", encoding="utf8")
    from io import BytesIO
    initial = build(BytesIO(),titles,{})
    dest = STAGE/(NAME+".pdf")
    final = build(dest,titles,initial)
    assert initial == final
    assert {f"pdf-{n}" for n in range(1,404)} == {k for k in final if k.startswith("pdf-")}
    report = {"pdf":str(dest.relative_to(VOLUME)), "sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),
              "titles":titles,"source_files":[p.name for p in FILES],"positions":final,
              "fonts":{k:len(v) for k,v in fonts_used.items()}}
    (STAGE/"定位.json").write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding="utf8")
    print(dest, report["sha256"])


if __name__ == "__main__":
    main()
