"""Build a clearly labelled, reviewable stage PDF from volume 15 Chinese Markdown.

Run with the bundled Python. Inputs are never modified; output is restricted to
china/tmp/volume15. This script does not publish a formal reading edition.
Run the PDF skill's artifact-start marker before the first authoring invocation.

Example (from cambridge_history/china):
  python -X utf8 scripts/build_volume15_stage.py --input 第十五卷/第02章（中文）.md \
    --scope "第2章原书107至112页" --date 2026-11-08
  python -X utf8 scripts/qa_volume15_stage.py tmp/volume15/pdfs/15-阶段译稿.build.json
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import html
import json
import os
from pathlib import Path
import re
import textwrap
import unicodedata

from PIL import Image as PILImage
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfdoc, pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, Image, Indenter, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

import volume15_typography  # noqa: F401; install the project's CJK line breaker
from volume15_edition import EDITION_LABEL, MISSING, SCOPE, assemble, volume_inputs

ROOT = Path(__file__).resolve().parents[1]
STAGE_ROOT = ROOT / "tmp/volume15"
W, H, M = 176 * mm, 250 * mm, 19 * mm
BODY_BOTTOM = M + 2 * mm
BODY_TOP = H - M - 3 * mm
BODY_WIDTH = W - 2 * M
INK = colors.HexColor("#263847")
MUTED = colors.HexColor("#64727b")
RULE = colors.HexColor("#d9dfe2")
LINK = "#405d72"
ANCHOR_RE = re.compile(r'<a\s+id="([^"]+)"\s*></a>')
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
TOKEN_RE = re.compile(
    r'(<a\s+id="[^"]+"\s*></a>|<!--.*?-->|\[\^[^\]]+\]|'
    r'\*\*[^\n]+?\*\*|\*[^\n*]+?\*|`[^`]+`|'
    r'\[[^\]]+\]\((?:<[^>]+>|[^)]+)\))', re.S
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def project_path(value: str | Path) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else ROOT / path).resolve()


def stage_output(value: str | Path) -> Path:
    path = project_path(value)
    if not path.is_relative_to(STAGE_ROOT.resolve()):
        raise ValueError("阶段输出必须保存在本书 tmp/volume15 内，不能写入正式 output/pdf")
    return path


def plain(text: str) -> str:
    text = COMMENT_RE.sub("", ANCHOR_RE.sub("", text))
    text = re.sub(r"\[\^([^\]]+)\]", lambda m: m[1].rsplit("-", 1)[-1], text)
    text = re.sub(r"!?\[([^\]]+)\]\((?:<[^>]+>|[^)]+)\)", r"\1", text)
    text = re.sub(r"\*\*([^\n]+?)\*\*", r"\1", text)
    text = re.sub(r"\*([^\n*]+?)\*", r"\1", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


def strip_meta(text: str) -> str:
    return COMMENT_RE.sub("", ANCHOR_RE.sub("", text)).strip()


def markdown_blocks(text: str):
    """Keep indented, blank-separated footnote paragraphs with their definition.

    Do not strip indentation before recognizing continuation blocks. A note's
    continued paragraph must not become a new body paragraph merely because
    Markdown separates it with a blank line.
    """
    # Source bytes stay hash-bound as read, while parsing treats Windows and
    # Unix line endings identically. Otherwise CRLF blank lines are mistaken
    # for soft line breaks and can collapse an entire manuscript into a block.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Markdown permits consecutive definitions without intervening blank
    # lines. Each unindented definition starts its own note block.
    text = re.sub(r"(?m)(?<!\n)\n(?=\[\^[^\]\n]+\]:)", "\n\n", text)
    blocks = re.split(r"\n[ \t]*\n", text)
    index = 0
    while index < len(blocks):
        block = blocks[index]
        index += 1
        if re.match(r"\[\^[^\]]+\]:", strip_meta(block)):
            continuations = []
            while index < len(blocks):
                candidate = blocks[index]
                nonblank = [line for line in candidate.splitlines() if line.strip()]
                if not nonblank:
                    index += 1
                    continue
                if not all(line.startswith(("    ", "\t")) for line in nonblank):
                    break
                continuations.append(textwrap.dedent(candidate).strip())
                index += 1
            if continuations:
                block += "\n\n" + "\n\n".join(continuations)
        yield block


def style(name: str, **kwargs) -> ParagraphStyle:
    args = dict(
        fontName="Song", fontSize=10.5, leading=17.5, textColor=INK,
        spaceAfter=6, wordWrap="CJK", allowWidows=0, allowOrphans=0,
        splitLongWords=1, alignment=TA_JUSTIFY,
    )
    args.update(kwargs)
    return ParagraphStyle(name, **args)


class Anchor(Flowable):
    keepWithNext = True

    def __init__(self, names):
        super().__init__()
        self.names = names
        self.width = self.height = 0

    def draw(self):
        for name in self.names:
            self.canv.bookmarkHorizontal(name, 0, 0)


class Heading(Paragraph):
    def __init__(self, xml, text, key, level, styles):
        self.title_text, self.key, self.level = text, key, level
        super().__init__(xml, styles[f"h{min(level + 1, 3)}"])


class NamedCanvas(Canvas):
    def save(self):
        pairs = []
        for name, destination in sorted(self._destinations.items()):
            pairs.extend([pdfdoc.PDFString(name), destination])
        self._doc.Catalog.Names = pdfdoc.PDFDictionary({
            "Dests": pdfdoc.PDFDictionary({"Names": pdfdoc.PDFArray(pairs)})
        })
        super().save()


class StageBook(BaseDocTemplate):
    def __init__(self, output, title, label="阶段译稿"):
        self.label = label
        super().__init__(
            str(output), pagesize=(W, H), leftMargin=M, rightMargin=M,
            topMargin=M + 3 * mm, bottomMargin=BODY_BOTTOM,
            title=title, author="Roderick MacFarquhar; John K. Fairbank (eds.)",
            subject=f"{label}；范围及缺失状态见封面和阅读说明", pageCompression=1,
        )
        frame = Frame(
            M, BODY_BOTTOM, BODY_WIDTH, BODY_TOP - BODY_BOTTOM, id="body",
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
        )
        self.addPageTemplates(PageTemplate("body", [frame], onPageEnd=self.furniture))
        self.pass_no = 0

    def beforeDocument(self):
        self.current = f"剑桥中国史 第15卷 · {self.label}"
        self.headings = []
        self.outline_level = 0
        self.pass_no += 1

    def furniture(self, canvas, doc):
        if doc.page == 1:
            return
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(.35)
        canvas.line(M, H - M + 3 * mm, W - M, H - M + 3 * mm)
        canvas.setFillColor(MUTED)
        canvas.setFont("Song", 7.7)
        title = self.current
        while pdfmetrics.stringWidth(title, "Song", 7.7) > BODY_WIDTH:
            title = title[:-2] + "…"
        canvas.drawString(M, H - M + 7 * mm, title)
        canvas.setFont("Latin", 9)
        canvas.drawCentredString(W / 2, M - 7 * mm, str(doc.page))
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if not isinstance(flowable, Heading):
            return
        self.canv.bookmarkHorizontalAbsolute(flowable.key, self.frame._y + flowable.height)
        level = min(flowable.level, self.outline_level + 1)
        self.canv.addOutlineEntry(flowable.title_text, flowable.key, level=level, closed=level > 0)
        self.outline_level = level
        self.headings.append({
            "title": flowable.title_text, "key": flowable.key,
            "level": level, "page": self.page,
        })
        if flowable.level == 0:
            self.current = flowable.title_text
        toc_level = min(flowable.level, 1)
        if self.label == EDITION_LABEL and flowable.level > 1:
            return
        toc_text = html.escape(flowable.title_text)
        # Long thematic headings read more clearly as a title and subtitle than
        # as one dense line. The second line uses the TOC's hanging indentation;
        # dot leaders and its page number are emitted after the final line.
        if toc_level and "：" in flowable.title_text and pdfmetrics.stringWidth(flowable.title_text, "Song", 9.5) > 210:
            first, continuation = flowable.title_text.split("：", 1)
            toc_text = html.escape(first + "：") + "<br/>" + html.escape(continuation)
        self.notify("TOCEntry", (toc_level, toc_text, self.page, flowable.key))


class Renderer:
    def __init__(self):
        fonts = {
            "Song": "simsun.ttc", "Hei": "simhei.ttf", "Kai": "simkai.ttf",
            "Latin": "times.ttf", "LatinB": "timesbd.ttf", "LatinI": "timesi.ttf",
            "LatinBI": "timesbi.ttf", "Symbols": "seguisym.ttf", "Arial": "arial.ttf",
        }
        font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name, filename in fonts.items():
            path = font_dir / filename
            if not path.is_file():
                raise FileNotFoundError(f"排版字体不存在：{path}")
            pdfmetrics.registerFont(TTFont(name, str(path)))
        self.fonts = {name: {"path": str(font_dir / filename), "sha256": digest(font_dir / filename)} for name, filename in fonts.items()}
        self.coverage = {name: set(pdfmetrics.getFont(name).face.charToGlyph) for name in fonts}
        self.missing = Counter()
        self.anchors = Counter()
        self.refs = Counter()
        self.defs = Counter()
        self.units = []
        self.images = []
        self.heading_no = 0
        self.styles = {
            "body": style("body"),
            "quote": style("quote", fontSize=10.2, leading=17, leftIndent=15, rightIndent=12, spaceBefore=3, spaceAfter=9, alignment=TA_LEFT),
            "editorial": style("editorial", fontSize=9, leading=14, textColor=MUTED, leftIndent=12, rightIndent=8, spaceBefore=4, spaceAfter=8, alignment=TA_LEFT),
            "note": style("note", fontSize=8.8, leading=13.3, leftIndent=19, firstLineIndent=-19, spaceAfter=6, alignment=TA_LEFT),
            "note_cont": style("note_cont", fontSize=8.8, leading=13.3, leftIndent=19, firstLineIndent=0, spaceAfter=6, alignment=TA_LEFT),
            "meta": style("meta", fontSize=8.5, leading=13, textColor=MUTED, alignment=TA_LEFT),
            "h1": style("h1", fontName="Hei", fontSize=21, leading=30, spaceBefore=10, spaceAfter=17, alignment=TA_LEFT, keepWithNext=True),
            "h2": style("h2", fontName="Hei", fontSize=14, leading=21, spaceBefore=16, spaceAfter=9, alignment=TA_LEFT, keepWithNext=True),
            "h3": style("h3", fontName="Hei", fontSize=11.5, leading=18, spaceBefore=12, spaceAfter=7, alignment=TA_LEFT, keepWithNext=True),
            "cover": style("cover", fontName="Hei", fontSize=28, leading=41, spaceAfter=20, alignment=TA_LEFT),
            "coverSmall": style("coverSmall", fontSize=12, leading=21, spaceAfter=15, alignment=TA_LEFT),
            "table": style("table", fontSize=8.5, leading=12.8, spaceAfter=0, alignment=TA_LEFT),
        }

    def font_for(self, ch, bold=False, italic=False, base="Song"):
        if ord(ch) < 0x2E80 and ch not in "，。；：！？、（）《》【】“”‘’—…":
            font = "LatinBI" if bold and italic else "LatinB" if bold else "LatinI" if italic else "Latin"
        else:
            font = "Hei" if bold else "Kai" if italic else base
        if ord(ch) in self.coverage[font]:
            return font
        for fallback in [base, "Song", "Latin", "Arial", "Symbols"]:
            if ord(ch) in self.coverage[fallback]:
                return fallback
        self.missing[ch] += 1
        return "Song"

    def runs(self, text, bold=False, italic=False, base="Song"):
        result, buffer, last = [], [], None
        for ch in unicodedata.normalize("NFC", re.sub(r"[\n\r\t]", " ", text)):
            font = self.font_for(ch, bold, italic, base)
            if font != last and buffer:
                result.append(f'<font name="{last}">{html.escape("".join(buffer))}</font>')
                buffer = []
            last = font
            buffer.append(ch)
        if buffer:
            result.append(f'<font name="{last}">{html.escape("".join(buffer))}</font>')
        return "".join(result)

    def inline(self, text, bold=False, italic=False, base="Song"):
        output, pos = [], 0
        for match in TOKEN_RE.finditer(text):
            output.append(self.runs(text[pos:match.start()], bold, italic, base))
            token = match[0]
            if token.startswith("<!--"):
                pass
            elif token.startswith("<a"):
                key = ANCHOR_RE.fullmatch(token)[1]
                self.anchors[key] += 1
                output.append(f'<a name="{html.escape(key, quote=True)}"/>')
            elif token.startswith("[^"):
                nid = token[2:-1]
                self.refs[nid] += 1
                key = f"ref-{nid}-{self.refs[nid]}"
                output.append(f'<a name="{key}"/><super><link href="#note-{nid}" color="{LINK}">{self.runs(nid.rsplit("-", 1)[-1])}</link></super>')
            elif token.startswith("**"):
                output.append(self.inline(token[2:-2], True, italic, base))
            elif token.startswith("*"):
                output.append(self.inline(token[1:-1], bold, True, base))
            elif token.startswith("`"):
                output.append(self.runs(token[1:-1], bold, italic, base))
            else:
                label = re.match(r"\[([^\]]+)\]", token)[1]
                target = token[token.index("](") + 2:-1].strip("<>")
                fragment = self.inline(label, bold, italic, base)
                if target.startswith(("https://", "http://", "#")):
                    fragment = f'<link href="{html.escape(target, quote=True)}" color="{LINK}">{fragment}</link>'
                output.append(fragment)
            pos = match.end()
        output.append(self.runs(text[pos:], bold, italic, base))
        return "".join(output)

    def paragraph(self, text, which="body", bold=False):
        self.units.append(plain(text))
        selected = self.styles[which]
        return Paragraph(self.inline(text, bold=bold, base=selected.fontName), selected)

    def anchor_block(self, block):
        names = ANCHOR_RE.findall(block)
        self.anchors.update(names)
        return [Anchor(names)] if names else []

    def heading(self, title, level):
        self.heading_no += 1
        self.units.append(plain(title))
        xml = self.inline(title, bold=True, base="Hei")
        year_range = re.fullmatch(r"(.+：)(\d{4}—\d{4}年)", title)
        if level == 0 and year_range and pdfmetrics.stringWidth(title, "Hei", self.styles["h1"].fontSize) > BODY_WIDTH - 4:
            # Keep the date together when a long chapter title needs two lines.
            xml = "<br/>".join(self.inline(line, bold=True, base="Hei") for line in year_range.groups())
        return Heading(xml, plain(title), f"heading-{self.heading_no:03d}", level, self.styles)

    def table(self, block, *, inline_anchors=False):
        visible = COMMENT_RE.sub("", block) if inline_anchors else strip_meta(block)
        lines = [line.strip() for line in visible.splitlines() if line.strip()]
        data = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
        if len(data) > 1 and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in data[1]):
            data.pop(1)
        ncol = max(map(len, data))
        data = [row + [""] * (ncol - len(row)) for row in data]
        headers = [plain(cell) for cell in data[0]]
        conversion = ncol == 8 and set(headers) == {"汉语拼音", "威妥玛式"}
        if conversion:
            self.styles.setdefault("conversion", style("conversion", fontSize=8, leading=10, spaceAfter=0, alignment=TA_LEFT))
        rows = [[self.paragraph(cell, "conversion" if conversion else "table", bold=i == 0)
                 for cell in row] for i, row in enumerate(data)]
        if ncol == 2 and headers == ["项目", "原书页码"]:
            widths = [BODY_WIDTH * ratio for ratio in [.86, .14]]
        elif ncol == 3 and headers == ["缩略语", "原文", "中文"]:
            widths = [BODY_WIDTH * ratio for ratio in [.15, .49, .36]]
        elif ncol == 3 and headers[-1] == "原书页码" and headers[0] in {"图号", "表号"}:
            widths = [BODY_WIDTH * ratio for ratio in [.11, .75, .14]]
        elif ncol == 3 and headers[-1] == "中文" and all("原文" in cell for cell in headers[:2]):
            widths = [BODY_WIDTH * ratio for ratio in [.37, .37, .26]]
        elif ncol == 4 and headers[1] == headers[3] == "中文":
            widths = [BODY_WIDTH * ratio for ratio in [.28, .22, .28, .22]]
        else:
            widths = [BODY_WIDTH / ncol] * ncol
        # A repeated header is itself a row: leave at least two data rows in
        # the final fragment, rather than counting a header plus one lone row.
        statistical = ncol >= 6
        result = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT", rowSplitRange=(2, -3) if len(rows) > 5 and not statistical else None)
        if statistical and len(rows) > 5:
            # A split-range constraint can split its remainder again in the
            # same frame, repeating the header halfway down one page. These
            # row groups instead keep the final three data rows together.
            result.setStyle(TableStyle([
                ("NOSPLIT", (0, 0), (-1, 2)),
                ("NOSPLIT", (0, -3), (-1, -1)),
            ]))
        if conversion:
            vertical_padding = 1
        elif headers == ["缩略语", "原文", "中文"]:
            vertical_padding = 1.35
        else:
            vertical_padding = 3 if ncol == 4 and headers[1] == headers[3] == "中文" else 3.5
        result.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf1f4")),
            ("LINEBELOW", (0, 0), (-1, 0), .5, RULE),
            ("LINEBELOW", (0, 1), (-1, -1), .25, RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), vertical_padding),
            ("BOTTOMPADDING", (0, 0), (-1, -1), vertical_padding),
        ]))
        return result

    def markdown(self, text, input_path):
        story = []
        first_heading = True
        blocks = list(markdown_blocks(text))
        consumed = set()
        image_anchor_prefixes = {}
        for block_index, raw in enumerate(blocks):
            if block_index in consumed:
                continue
            block = raw.strip()
            visible = strip_meta(block)
            if not block:
                continue
            if not visible:
                anchor_flows = self.anchor_block(block)
                following_index = block_index + 1
                while following_index < len(blocks) and not strip_meta(blocks[following_index]):
                    following_index += 1
                if following_index < len(blocks) and strip_meta(blocks[following_index]).startswith("!["):
                    # A figure's explicit bookmark must follow the figure when
                    # KeepTogether moves it to the next page, rather than being
                    # stranded at the bottom of the preceding text page.
                    image_anchor_prefixes.setdefault(following_index, []).extend(anchor_flows)
                else:
                    story.extend(anchor_flows)
                continue
            heading = re.fullmatch(r"(#{1,4}) ([^\n]+)", visible)
            if heading:
                story.extend(self.anchor_block(block))
                level, title = len(heading[1]) - 1, heading[2]
                if level == 0 and not first_heading:
                    story.append(PageBreak())
                story.append(self.heading(title, level))
                first_heading = False
                continue
            note = re.fullmatch(r"\[\^([^\]]+)\]:\s*(.*)", visible, re.S)
            if note:
                nid, content = note.groups()
                self.defs[nid] += 1
                story.extend(self.anchor_block(block))
                label = nid.rsplit("-", 1)[-1]
                for paragraph_index, paragraph in enumerate(re.split(r"\n[ \t]*\n", content)):
                    if not paragraph.strip():
                        continue
                    if paragraph_index == 0:
                        xml = f'<a name="note-{nid}"/><link href="#ref-{nid}-1" color="{LINK}">{self.runs(label)}</link>{self.runs(". ")}{self.inline(paragraph)}'
                        self.units.append(label + ". " + plain(paragraph))
                        story.append(Paragraph(xml, self.styles["note"]))
                    else:
                        self.units.append(plain(paragraph))
                        story.append(Paragraph(self.inline(paragraph), self.styles["note_cont"]))
                continue
            image = re.fullmatch(r"!\[([^\]]*)\]\((?:<([^>]+)>|([^\)]+))\)", visible)
            if image:
                inline_image_anchors = self.anchor_block(block)
                preceding_title = []
                if story and isinstance(story[-1], Heading):
                    # An outer keep-with-next chain containing an inner
                    # KeepTogether can leave the heading on the prior page.
                    # Put an immediately preceding figure title in the same
                    # group as its image, including any zero-height anchors.
                    preceding_title.insert(0, story.pop())
                    while story and isinstance(story[-1], Anchor):
                        preceding_title.insert(0, story.pop())
                caption, angled, simple = image.groups()
                path = (input_path.parent / (angled or simple)).resolve()
                if not path.is_relative_to(ROOT):
                    raise ValueError(f"图像必须在本书目录内：{path}")
                with PILImage.open(path) as source:
                    width, height = source.size
                if path.name == "front-title-publisher-emblem.png":
                    scale = min(65 * mm / width, 40 * mm / height)
                else:
                    scale = min(BODY_WIDTH / width, 154 * mm / height)
                picture = Image(str(path), width=width * scale, height=height * scale)
                picture.hAlign = "LEFT"
                group = preceding_title + inline_image_anchors + image_anchor_prefixes.pop(block_index, []) + [picture, Spacer(1, 3 * mm)]
                explicit_caption = False
                if block_index + 1 < len(blocks):
                    following = blocks[block_index + 1]
                    following_visible = strip_meta(following)
                    # An image's alt text supplies its caption only when the
                    # manuscript has not already supplied that same caption.
                    # Keep a full translated caption/legend beside the image.
                    explicit_caption = bool(caption) and (
                        following_visible == caption or any(
                            following_visible.startswith(caption + punctuation)
                            for punctuation in "。；：，.,:;"
                        )
                    )
                    if explicit_caption:
                        group.append(self.paragraph(following.strip()))
                        consumed.add(block_index + 1)
                if not explicit_caption:
                    group.append(self.paragraph(caption, "meta"))
                story.append(KeepTogether(group))
                self.images.append({
                    "path": relative(path), "sha256": digest(path), "caption": caption,
                    "explicit_caption_used": explicit_caption, "native_pixels": [width, height],
                    "display_points": [width * scale, height * scale],
                    "effective_dpi": 72 / scale,
                })
                continue
            if visible.startswith("|"):
                story.extend(self.anchor_block(block))
                if input_path.name == "卷首（中文）.md":
                    # The printed book repeats headers at source-page breaks.
                    # Treat consecutive segments of the same table as one so a
                    # short final segment need not consume a separate PDF page.
                    table_lines = visible.splitlines()
                    next_index = block_index + 1
                    while next_index + 1 < len(blocks):
                        marker, follow = blocks[next_index:next_index + 2]
                        if strip_meta(marker) or not ANCHOR_RE.search(marker):
                            break
                        more = strip_meta(follow).splitlines()
                        if len(more) < 3 or more[:2] != table_lines[:2]:
                            break
                        marker_anchors = "".join(m.group() for m in ANCHOR_RE.finditer(marker))
                        # Anchor the first row of the continuation, even if a
                        # table split moves that row to a different PDF page.
                        more[2] = more[2].replace("| ", "| " + marker_anchors, 1)
                        table_lines.extend(more[2:])
                        consumed.update((next_index, next_index + 1))
                        next_index += 2
                    story.append(self.table("\n".join(table_lines), inline_anchors=True))
                else:
                    story.append(self.table(block))
                story.append(Spacer(1, 4 * mm))
                continue
            if visible.startswith(">"):
                content = re.sub(r"(?m)^> ?", "", block)
                which = "editorial" if "【译校说明】" in content else "quote"
                # Repeated quote markers separated by blank lines are distinct
                # paragraphs; lineated verse within one quoted block keeps its
                # explicit line breaks. Inline provenance anchors stay in place.
                for paragraph in re.split(r"\n[ \t]*\n", content):
                    self.units.append(plain(paragraph))
                    lines = paragraph.splitlines()
                    xml = "<br/>".join(self.inline(line) for line in lines)
                    flowable = Paragraph(xml, self.styles[which])
                    # Short lineated quotations (such as the eight-line maxim)
                    # read as a unit. Keep them together without disabling
                    # normal page splitting for long prose quotations.
                    short_lineated = 2 <= len(lines) <= 12 and len(plain(paragraph)) <= 320
                    story.append(KeepTogether([flowable]) if short_lineated else flowable)
                continue
            if visible.startswith(("- ", "* ")):
                # Each list line is a paragraph; preserve all literal text.
                story.extend(self.anchor_block(block))
                for line in visible.splitlines():
                    story.append(self.paragraph(line.strip(), "body"))
                continue
            if input_path.name == "参考书目（中文）.md":
                self.styles.setdefault(
                    "bibliography",
                    style("bibliography", fontSize=9.5, leading=14, spaceAfter=4, leftIndent=10, firstLineIndent=-10, alignment=TA_LEFT),
                )
                paragraph = self.paragraph(block, "bibliography")
            elif input_path.name == "卷首（中文）.md":
                self.styles.setdefault("front_prose", style("front_prose", fontSize=10, leading=15.5, spaceAfter=5))
                paragraph = self.paragraph(block, "front_prose")
            else:
                paragraph = self.paragraph(block)
            if re.fullmatch(r"\*\*[^\n]+\*\*", visible) or (
                block_index + 1 < len(blocks)
                and strip_meta(blocks[block_index + 1]).startswith("|")
            ):
                # Country labels also stay with an intervening grouped-column
                # explanation and its table, rather than ending a page alone.
                paragraph.keepWithNext = True
            story.append(paragraph)
        return story


def progress_scope(progress):
    if not isinstance(progress, dict):
        return None
    for key in ["stage_scope", "scope", "范围说明", "当前范围"]:
        value = progress.get(key)
        if isinstance(value, str) and value:
            return value
    current = progress.get("current_stage")
    return progress_scope(current) if isinstance(current, dict) else None


def build(args):
    progress_path = project_path(args.progress) if args.progress else ROOT / "第十五卷/翻译进度.json"
    progress_payload = progress_path.read_bytes() if progress_path.is_file() else None
    progress = json.loads(progress_payload.decode("utf-8")) if progress_payload is not None else None
    if args.edition:
        if args.input or args.scope:
            raise ValueError("全卷校订版使用进度记录的维护源和范围")
        inputs = volume_inputs(ROOT, progress or {})
    else:
        inputs = [project_path(p) for p in args.input] if args.input else sorted((ROOT / "第十五卷").glob("*中文）.md"))
    if not inputs:
        raise ValueError("未找到中文输入；请使用 --input 指定本轮实际编辑源")
    for path in inputs:
        if not path.is_relative_to(ROOT) or path.suffix.lower() != ".md" or not path.is_file():
            raise ValueError(f"输入须为本书目录中存在的 Markdown：{path}")
    scope = SCOPE if args.edition else args.scope or progress_scope(progress)
    if not scope:
        raise ValueError("须在进度中记录 stage_scope，或使用 --scope 明确阶段范围")
    output = stage_output(args.output)
    if output.suffix.lower() != ".pdf":
        raise ValueError("输出文件扩展名必须为 .pdf")
    manifest_path = stage_output(args.manifest) if args.manifest else output.with_suffix(".build.json")
    renderer = Renderer()
    title = "剑桥中国史 第15卷"
    label = EDITION_LABEL if args.edition else "阶段译稿"
    missing_notice = MISSING if args.edition else args.missing_notice
    story = [
        Spacer(1, 30 * mm), renderer.paragraph(title, "cover"),
        renderer.paragraph("中华人民共和国下册", "coverSmall"),
        renderer.paragraph("1966—1982", "coverSmall"),
        Spacer(1, 9 * mm), renderer.paragraph(label, "coverSmall"),
        renderer.paragraph(scope, "body"), Spacer(1, 12 * mm),
        renderer.paragraph(missing_notice, "meta"),
    ]
    if args.edition:
        for para in (
            "主源为剑桥大学出版社1991年纸本版的在线文件。补译据施拉姆《毛泽东思想》第二部分，作者曾作编辑修改。",
            "第5章和第11章的局部印本缺文、图7的低清补源及尾声原注4缺释文，均在相应位置说明。中文史料引文未核中文原典时依英文回译。",
            "阅读目录页码指向本PDF；卷首译出的原书目录仍使用英文纸本页码。正文中的原注可点击，注号可返回正文。",
        ):
            story.append(renderer.paragraph(para, "meta"))
    else:
        story.append(renderer.paragraph("本文件只收录注明范围；未完成全卷校订和正式版核验。", "meta"))
    story.extend([renderer.paragraph(f"更新日期：{args.date}", "meta"), PageBreak()])
    story.append(renderer.heading("阅读目录", 0))
    toc = TableOfContents()
    toc.levelStyles = [
        style("toc0", fontSize=10, leading=16, spaceAfter=5, alignment=TA_LEFT, rightIndent=32),
        style("toc1", fontSize=9.5, leading=14.5, spaceAfter=3, alignment=TA_LEFT, leftIndent=24, firstLineIndent=-12, rightIndent=32),
    ]
    # Keep the aligned page-number column slightly inside the text frame.
    story.extend([Indenter(right=8), toc, Indenter(right=-8), PageBreak()])
    sources = []
    expected_anchors = Counter()
    for i, path in enumerate(inputs):
        if i:
            story.append(PageBreak())
        payload = path.read_bytes()
        text = payload.decode("utf-8")
        # Bind the exact bytes parsed, even when an author appends to the
        # maintenance manuscript while another process is laying out a trial.
        sources.append({"path": relative(path), "sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)})
        expected_anchors.update(ANCHOR_RE.findall(text))
        story.extend(renderer.markdown(text, path))
    unresolved = sorted(set(renderer.refs) - set(renderer.defs))
    unreferenced = sorted(set(renderer.defs) - set(renderer.refs))
    duplicates = {"notes": {k: n for k, n in renderer.defs.items() if n > 1}, "anchors": {k: n for k, n in renderer.anchors.items() if n > 1}}
    if unresolved or unreferenced or any(duplicates.values()) or renderer.missing:
        raise ValueError(json.dumps({"undefined_notes": unresolved, "unreferenced_notes": unreferenced, "duplicates": duplicates, "missing_glyphs": dict(renderer.missing)}, ensure_ascii=False))
    # Verify source anchors in prose, headings, tables, and notes were all retained.
    if expected_anchors != renderer.anchors:
        raise ValueError(f"页锚渲染不一致：{expected_anchors - renderer.anchors}")
    output.parent.mkdir(parents=True, exist_ok=True)
    doc = StageBook(output, f"{title}（{label}）", label)
    # The generated reading-contents title is not an entry in its own table.
    original_after = doc.afterFlowable
    def after_flowable(flowable):
        if isinstance(flowable, Heading) and flowable.title_text == "阅读目录":
            doc.canv.bookmarkHorizontalAbsolute(flowable.key, doc.frame._y + flowable.height)
            doc.canv.addOutlineEntry(flowable.title_text, flowable.key, level=0)
            doc.headings.append({"title": flowable.title_text, "key": flowable.key, "level": 0, "page": doc.page})
        else:
            original_after(flowable)
    doc.afterFlowable = after_flowable
    doc.multiBuild(story, maxPasses=6, canvasmaker=NamedCanvas)
    reader = PdfReader(output)
    collection = None
    if args.edition:
        merged_path = output.with_suffix(".合订稿.md")
        merged = assemble(inputs)
        # Images are relative to the maintenance directory in the final manuscript.
        # Preserve that same content here while marking where those images resolve.
        merged_path.write_text(merged, encoding="utf-8", newline="\n")
        collection = {"path": relative(merged_path), "sha256": digest(merged_path), "asset_base": "第十五卷/"}
    manifest = {
        "schema": 1, "stage_only": True, "date": args.date, "scope": scope,
        "edition_label": label, "whole_available_volume": args.edition, "missing_notice": missing_notice,
        "pdf": relative(output), "sha256": digest(output), "bytes": output.stat().st_size,
        "pages": len(reader.pages), "inputs": sources,
        "progress": {"path": relative(progress_path), "sha256": hashlib.sha256(progress_payload).hexdigest()} if progress_payload is not None else None,
        "font_files": renderer.fonts,
        "build_tools": {
            relative(Path(__file__).resolve()): digest(Path(__file__).resolve()),
            "scripts/volume15_typography.py": digest(ROOT / "scripts/volume15_typography.py"),
        },
        "source_anchors": dict(renderer.anchors), "note_definitions": dict(renderer.defs),
        "note_references": dict(renderer.refs), "missing_glyphs": dict(renderer.missing),
        "images": renderer.images, "headings": doc.headings, "layout_passes": doc.pass_no,
        "text_units": renderer.units,
        "body_rect_points": [M, H - BODY_TOP, W - M, H - BODY_BOTTOM],
        "verification": "构建结果；须运行自动检查并实际查看渲染图片后才能交付",
    }
    if collection:
        manifest["collection"] = collection
        manifest["build_tools"]["scripts/volume15_edition.py"] = digest(ROOT / "scripts/volume15_edition.py")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: manifest[key] for key in ["pdf", "sha256", "pages", "scope"]}, ensure_ascii=False, indent=2))
    print("构建清单：" + relative(manifest_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", action="store_true", help="以本卷已核对的全体维护源生成待核验中文校订版")
    parser.add_argument("--input", action="append", help="相对于本书目录的中文稿；可重复")
    parser.add_argument("--output", default="tmp/volume15/pdfs/15-阶段译稿.pdf")
    parser.add_argument("--manifest", help="默认与 PDF 同目录的 .build.json")
    parser.add_argument("--progress", help="默认第十五卷/翻译进度.json")
    parser.add_argument("--scope", help="本轮明确翻译范围；优先于进度记录")
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--missing-notice", default="现存原书缺第1章（原书1—104页）及1025页起的词汇索引。")
    build(parser.parse_args())


if __name__ == "__main__":
    main()
