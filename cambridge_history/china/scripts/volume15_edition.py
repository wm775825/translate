"""Use the reviewed volume 15 manuscript in the order of the printed book."""
from __future__ import annotations

from pathlib import Path
import re


EDITION_LABEL = "中文校订版"
SCOPE = "第1章另版补译；第2—12章、卷首、分部页、尾声、附录、书目述评及参考书目。"
MISSING = "原卷第1章（原书1—104页）和词汇索引（1025—1108页）缺失；第1章另附施拉姆1989年专著对应部分的补译。"


def volume_inputs(root: Path, progress: dict) -> list[Path]:
    book = root / "第十五卷"
    if progress.get("volume") != 15 or not progress.get("front_matter", {}).get("translation_complete"):
        raise ValueError("卷首和第15卷的翻译进度须已核验")
    if set(progress.get("content_complete_chapters", [])) != set(range(2, 13)):
        raise ValueError("须核对第2—12章的完整译文")
    chapters = {}
    for n in range(1, 13):
        matches = sorted(book.glob(f"第{n:02}章 *中文）.md"))
        if len(matches) != 1 or (n == 1 and "补译" not in matches[0].name):
            raise ValueError(f"第{n}章应有唯一维护稿，第1章须明确标作补译")
        chapters[n] = matches[0]
    parts = {entry["part"]: book / entry["file"] for entry in progress["part_dividers"]}
    if set(parts) != set(range(1, 6)):
        raise ValueError("分部维护稿未齐")
    back = progress["back_matter"]
    if back["bibliography"]["translated_full_pdf_pages"] != [861, 946]:
        raise ValueError("参考书目未完成")
    inputs = [book / progress["front_matter"]["file"], chapters[1]]
    for n, chapter_numbers in enumerate(((2, 3), (4, 5), (6, 7, 8), (9, 10, 11), (12,)), 1):
        inputs.extend([parts[n], *(chapters[k] for k in chapter_numbers)])
    inputs.extend(book / back[k]["file"] for k in ("epilogue", "appendices", "bibliographical_essays", "bibliography"))
    if len(set(inputs)) != 22 or not all(p.is_file() for p in inputs):
        raise ValueError("合订源应为22份唯一的中文维护稿")
    return inputs


def assemble(inputs: list[Path], *, heading: str = "剑桥中国史 第15卷：中华人民共和国下册") -> str:
    """Assets remain relative to the maintenance directory in the merged manuscript."""
    body = [f"# {heading}", f"> {MISSING}", "> 本稿由卷首、分部、各章及卷末维护稿合订。原书页码和来源标记均保留。"]
    for path in inputs:
        body.append(f"<!-- maintenance source: {path.name} -->\n\n" + path.read_text(encoding="utf-8").rstrip())
    merged = "\n\n".join(body) + "\n"
    main = [int(v) for v in re.findall(r'<a id="pdf-(\d+)"></a>', merged)]
    supplement = [int(v) for v in re.findall(r'<a id="schram-pdf-(\d+)"></a>', merged)]
    if main != list(range(1, 947)) or supplement != list(range(105, 204)):
        raise ValueError("合订源页必须按顺序连续覆盖主卷946页和补译99页")
    return merged
