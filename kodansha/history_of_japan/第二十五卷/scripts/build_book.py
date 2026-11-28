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
from reportlab.platypus import (CondPageBreak, Image, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from build_sample import ACCENT, H, INK, MARGIN, ROOT as VOLUME, W, style as fmt


def style(name, font="Song", size=11, leading=17, **options):
    return fmt(name, font, size, leading, **options)

SRC = VOLUME / "中文译稿"
FILES = [next(SRC.glob(p)) for p in ("00_*", "前言_*", "目录_*")] + sorted(p for p in SRC.glob("[0-9]*.md") if not p.name.startswith("00_"))
STAGE = VOLUME / "tmp/整书排版"
NAME = "第二十五卷 日本何去何从 中文校订版"
ANCHOR = re.compile(r'<a id="([\w-]+)"></a>(?:<!--.*?-->)?')
LINK = re.compile(r'\[([^]]+)\]\(([^)]*#([\w-]+))\)')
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
CLOSE_BODY = style("body-compact", size=11.5, leading=18.20, firstLineIndent=23, spaceAfter=4.75, allowWidows=0)
PREFACE_BODY = style("preface", size=11.5, leading=17.15, firstLineIndent=23, spaceAfter=4, allowWidows=0)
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
    chrono = raw[0][0] == "西历及年号"
    def cell(i, j, c):
        head = pending if (i,j)==(0,0) else ""
        if chrono and i > 0 and j == 0 and "\u3000" in c:
            year, era = c.split("\u3000", 1)
            lines = [year]
            if "／" in era:
                a, b = era.split("／", 1)
                lines.extend([a + "／", b])
            else:
                lines.append(era)
            return Paragraph(head + "<br/>".join(rich(part, CELL.fontName) for part in lines), CELL)
        return textblock(c, CELL, head)
    cells = [[cell(i, j, c) for j,c in enumerate(row)] for i,row in enumerate(raw)]
    n = len(raw[0])
    if n == 2:
        fractions = (.18, .82) if raw[0][0] in ("日期","类别") else (.30, .70)
    elif chrono:
        fractions = (.19, .08, .73)
    elif raw[0][0] == "卷" and n==3:
        fractions = (.08, .49, .43)
    elif n == 3:
        fractions = (.36, .32, .32)
    elif n == 4:
        fractions = (.19, .37, .22, .22)
    elif n == 5:
        fractions = (.28, .24, .18, .15, .15)
    elif n == 7:
        fractions = (.21, .17, .17, .14, .09, .09, .13)
    else:
        raise ValueError(f"未定义的表格栏数 {n}")
    obj = Table(cells, colWidths=[WIDTH*x for x in fractions], repeatRows=1)
    obj.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e7ebe7")),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, colors.HexColor("#f6f7f5")]),
            ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LINEBELOW",(0,-1),(-1,-1),.45,INK),
            ("LEFTPADDING",(0,0),(-1,-1),3),("RIGHTPADDING",(0,0),(-1,-1),3)]))
    if raw[0][0] in ("日期","类别"):
        obj.setStyle(TableStyle([("TOPPADDING",(0,0),(-1,-1),2.5),("BOTTOMPADDING",(0,0),(-1,-1),2.5)]))
    obj.spaceAfter = 5
    return obj


def publication_text(path):
    raw = path.read_text(encoding="utf-8-sig")
    # 分章稿保留可单独阅读的脚注，合订时将注释放回原书卷末对应页。
    if path.name.startswith("01_"):
        raw = re.sub(r"^\[\^ch1-\d+\]: .+$", "", raw, flags=re.M)
        raw = re.sub(r"\[\^ch1-(\d+)\]", r"[〔\1〕](#note-\1)", raw)
    return raw.strip()


def blocks(path):
    raw = re.sub(r"<!--(?! PDF page).*?-->", "", publication_text(path), flags=re.S)
    return re.split(r'\n\s*\n',raw.strip())


def chapter(path, ix):
    seq = blocks(path)
    pending, i, sub = "", 0, 0
    while i < len(seq):
        b = seq[i].strip()
        i += 1
        if ANCHOR.sub("",b).strip() == "":
            if path.name.startswith("00_") and any(f'id="pdf-{n}"' in b for n in range(2,13)):
                yield PageBreak()
            pending += "".join(anchor(m[1]) for m in ANCHOR.finditer(b))
            continue
        heading = re.match(r'^(#{1,3}) (.*)$',b)
        fig = PICTURE.fullmatch(b)
        if heading:
            level = len(heading[1])
            key = f"part-{ix}" if level == 1 else f"sec-{ix}-{sub}"
            para = textblock(heading[2],[TITLE,SECTION,SUB][level-1],pending+anchor(key))
            if level == 3 and path.name.startswith("06"):
                # 为年份、表头和首行留足空间，允许长表使用本页余下版心。
                yield CondPageBreak(79)
                para.keepWithNext = False
            if level < 3:
                para.outline_data = (heading[2],key,level-1)
            sub += 1
            yield para
        elif fig:
            name = path.parent / fig[2]
            with Bitmap.open(name) as img:
                iw, ih = img.size
            # 宽幅图表、地图使用整个版心，肖像和普通图依图幅缩放。
            height = (121 if path.name.startswith("00_") else 104 if "map" in name.stem else 81)*mm
            if name.stem == 'p073':
                height = 71.5*mm
            factor = min(WIDTH/iw, height/ih, .65)
            pic = Image(str(name), width=iw*factor, height=ih*factor)
            pic.hAlign = "CENTER"
            pic.spaceBefore = 4
            if pending:
                mark = Paragraph(pending, style("anchor",size=1,leading=.1,keepWithNext=True))
                yield mark
            yield pic
            if not re.fullmatch(r"原图 *[0-9]+",fig[1]):
                pic.keepWithNext = True
                yield textblock(fig[1],CAP)
        elif b.startswith("|"):
            if pending:
                yield Paragraph(pending, CAP)
            yield grid(b,"")
        elif b.startswith(">"):
            lines = [s.lstrip("> ").strip() for s in b.splitlines()]
            yield Paragraph(pending+"<br/>".join(rich(line) for line in lines if line),QUOTE)
        else:
            fmt = (INDEX if path.name.startswith("09") else BIB if path.name.startswith("08") else SMALL if path.name.startswith("目录")
                   else QUOTE if b.startswith("〔译校记〕") else PREFACE_BODY if path.name.startswith("前言")
                   else CLOSE_BODY if path.name.startswith(("01_","02_","07_")) else BODY)
            # 换行来自竖排分行、分栏或署名，保留原分组。
            yield Paragraph(pending + "<br/>".join(rich(s) for s in b.splitlines()),fmt)
        pending = ""
    if pending:
        yield Paragraph(pending,CAP)


class Reader(SimpleDocTemplate):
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
        c.drawString(MARGIN,H-12*mm,"讲谈社《日本的历史》　第二十五卷")
        c.drawRightString(W-MARGIN,H-12*mm,"日本何去何从")
        c.setStrokeColor(colors.HexColor("#cdc1b8"))
        c.line(MARGIN,H-15*mm,W-MARGIN,H-15*mm)
    c.setFont("Song",9)
    c.setFillColor(INK)
    c.drawRightString(W-MARGIN,10*mm,str(doc.page))


def build(dest, titles, numbers):
    doc = Reader(str(dest) if isinstance(dest,Path) else dest, pagesize=(W,H), leftMargin=MARGIN,rightMargin=MARGIN,
                 topMargin=20*mm,bottomMargin=18*mm,title="日本何去何从 · 中文校订版",
                 author="卡罗尔·格鲁克、姜尚中、泰莎·莫里斯－铃木、比屋根照夫、岩崎奈绪子、Takashi Fujitani、哈里·哈鲁图尼安")
    doc.positions = {}
    cover_title = style("book", "Hei", 30, 48, spaceAfter=18)
    flow = [Spacer(1,54*mm),textblock("讲谈社《日本的历史》　第二十五卷",SECTION),
            Spacer(1,8*mm),textblock("日本何去何从",cover_title),textblock("卡罗尔·格鲁克　姜尚中　泰莎·莫里斯－铃木",TOC),textblock("比屋根照夫　岩崎奈绪子　Takashi Fujitani",TOC),textblock("哈里·哈鲁图尼安　著",TOC),
            Spacer(1,25*mm),textblock("中文校订版",SMALL),textblock("据讲谈社二〇〇三年一月第一刷译出",SMALL),
            PageBreak(),textblock("目录",TITLE)]
    rows = []
    for ix,title in enumerate(titles):
        key = f"part-{ix}"
        num = str(numbers.get(key,[""])[0])
        rows.append([Paragraph(f'<link href="#{key}">{rich(title)}</link>',TOC),
                     Paragraph(f'<link href="#{key}">{num}</link>',style("num",size=11,leading=18,alignment=2))])
    t = Table(rows,colWidths=[WIDTH-42,42])
    t.setStyle(TableStyle([("LINEBELOW",(0,0),(-1,-1),.25,colors.HexColor("#dfd8d0")),
                           ("BOTTOMPADDING",(0,0),(-1,-1),2),("TOPPADDING",(0,0),(-1,-1),2)]))
    flow.extend([t,Spacer(1,8*mm),textblock("此目录列中文阅读版页码。卷首原书目录及卷末索引保留原书页码；点击索引数字可跳至该页译文。第一章的52条原注集中于卷末，注号可往返正文与原注。书内所说的“现在”以及人物职衔、参观信息，均依2003年初版。",SMALL)])
    for ix,path in enumerate(FILES):
        flow.append(PageBreak())
        flow.extend(chapter(path,ix))
    doc.build(flow,onFirstPage=page_frame,onLaterPages=page_frame)
    return doc.positions


def main():
    rl_config.useA85 = False
    fonts()
    STAGE.mkdir(exist_ok=True,parents=True)
    # 第一章可单读，因此保留一份 Markdown 脚注。两份文字失配时中止发布。
    first = next(p for p in FILES if p.name.startswith("01_"))
    endnotes = next(p for p in FILES if p.name.startswith("08_"))
    chapter_notes = dict(re.findall(r"^\[\^ch1-(\d+)\]: (.+)$",first.read_text(encoding="utf8"),re.M))
    volume_notes = dict(re.findall(r'^<a id="note-(\d+)"></a>\[〔\d+〕\]\([^)]+\)　(.+)$',endnotes.read_text(encoding="utf8"),re.M))
    assert len(chapter_notes) == 52 and chapter_notes == {n:ANCHOR.sub("",v) for n,v in volume_notes.items()}
    titles = [next(b[2:] for b in blocks(f) if b.startswith("# ")) for f in FILES]
    manuscript = "\n\n".join(publication_text(p).replace("../assets/","assets/") for p in FILES)
    manuscript = re.sub(r'\]\([^()\n#]+\.md#','](#',manuscript)
    (STAGE/(NAME+".md")).write_text(manuscript+"\n", encoding="utf8")
    from io import BytesIO
    initial = build(BytesIO(),titles,{})
    dest = STAGE/(NAME+".pdf")
    final = build(dest,titles,initial)
    assert initial == final
    assert {f"pdf-{n}" for n in range(1,406)} == {k for k in final if k.startswith("pdf-")}
    report = {"pdf":str(dest.relative_to(VOLUME)), "sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),
              "titles":titles,"source_files":[p.name for p in FILES],"positions":final,
              "fonts":{k:len(v) for k,v in fonts_used.items()}}
    (STAGE/"定位.json").write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding="utf8")
    print(dest, report["sha256"])


if __name__ == "__main__":
    main()
