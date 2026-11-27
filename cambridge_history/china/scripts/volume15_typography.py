"""Project CJK punctuation/Western word wrapping, adapted from the Sowell reader.

Keeps closing punctuation off the start of lines and opening punctuation off
the end; retains superscript note references beside their preceding text.
"""
import unicodedata
import reportlab.platypus.paragraph as rl_paragraph
from reportlab.platypus import Paragraph


def chinese_frag_split(frags, maxWidths, calcBounds, encoding="utf8"):
    units = []
    for frag in frags:
        text = frag.text.decode(encoding) if isinstance(frag.text, bytes) else frag.text
        units.extend(rl_paragraph.cjkU(ch, frag, encoding) for ch in text or [""])
    cannot_start = set("，。；：！？、）》〉】」』〕］％‰…,.!?:;)]}’”")
    cannot_end = set("（《〈【「『〔［([{‘“")
    n = len(units)
    previous, following, char = [""] * n, [""] * n, ""
    for i, unit in enumerate(units):
        if unit:
            char = str(unit)
        previous[i] = char
    char = ""
    for i in range(n - 1, -1, -1):
        following[i] = char
        if units[i]:
            char = str(units[i])

    def allowed(i):
        if i >= n:
            return True
        before = previous[i - 1] if i else ""
        after = following[i - 1] if i else str(units[0])
        if not before or not after:
            return True
        if (before in "-/" and after.isdigit()) or (after in "-/" and before.isdigit()):
            return False
        if after in cannot_start or before in cannot_end or unicodedata.category(after).startswith("M"):
            return False
        j = i
        while j < n and not units[j]:
            j += 1
        if j < n and getattr(units[j].frag, "rise", 0) > 0:
            return False
        return before.isspace() or after.isspace() or ord(before) >= 0x2E80 or ord(after) >= 0x2E80 or before in "-/"

    lines, start = [], 0
    while start < n:
        width = maxWidths[min(len(lines), len(maxWidths) - 1)]
        used, i, last, forced = 0, start, None, False
        while i < n:
            unit = units[i]
            unit_width = unit.width
            if hasattr(unit_width, "normalizedValue"):
                unit_width._normalizer = width
                unit_width = unit_width.normalizedValue(width)
            if hasattr(unit.frag, "lineBreak"):
                i += 1
                forced = True
                break
            if used + unit_width > width + .0001 and i > start:
                break
            used += unit_width
            i += 1
            if allowed(i):
                last = i
        if i < n and not forced and last and last > start:
            i = last
        if i <= start:
            i = start + 1
        chunk = units[start:i]
        while chunk and str(chunk[-1]).isspace() and not hasattr(chunk[-1].frag, "cbDefn"):
            chunk.pop()
        used = sum(float(unit.width) if not hasattr(unit.width, "normalizedValue") else unit.width.normalizedValue(width) for unit in chunk)
        if chunk:
            lines.append(rl_paragraph.makeCJKParaLine(chunk, width, used, width - used, forced, calcBounds))
        start = i
        while start < n and str(units[start]).isspace() and not hasattr(units[start].frag, "cbDefn"):
            start += 1
    return rl_paragraph.ParaLines(kind=1, lines=lines)


rl_paragraph.cjkFragSplit = chinese_frag_split
_original_break_lines = Paragraph.breakLinesCJK


def all_chinese_lines(self, maxWidths):
    if not self.frags:
        return _original_break_lines(self, maxWidths)
    if not isinstance(maxWidths, (list, tuple)):
        maxWidths = [maxWidths]
    self.height = 0
    rl_paragraph._handleBulletWidth(self.bulletText, self.style, maxWidths)
    if hasattr(self, "blPara") and getattr(self, "_splitpara", 0):
        return self.blPara
    auto = getattr(self, "autoLeading", getattr(self.style, "autoLeading", ""))
    return chinese_frag_split(self.frags, maxWidths, auto not in ("", "off"))


Paragraph.breakLinesCJK = all_chinese_lines
