"""Read-only data and Markdown helpers for volume 15 continuation tools."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "第十五卷"
DATA = ROOT / "data/volume15"
PROGRESS = BOOK / "翻译进度.json"
ANCHOR = re.compile(r'<a\s+id="([^"]+)"\s*></a>')
PAGE_ANCHOR = re.compile(r"^(?:(schram)-)?pdf-(\d+)$")
NOTE_DEFINITION = re.compile(r"(?m)^\[\^([^\]]+)\]:[ \t]*")
NOTE_REFERENCE = re.compile(r"\[\^([^\]]+)\](?!:)")


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def path_from(value: str | Path, base: Path = ROOT) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else base / path).resolve()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_name(key: str) -> str:
    return "volume15" if key == "main" else "schram"


def source_json_path(key: str) -> Path:
    return DATA / ("volume15-pages.json" if key == "main" else "schram-pages.json")


def source_document(key: str):
    path = source_json_path(key)
    document = read_json(path)
    rows = {int(row["pdf_page"]): row for row in document["pages"]}
    return path, document, rows


def source_text(row: dict, raw: bool = False):
    fields = ["raw_layout_text"] if raw else [
        "layout_text_with_recorded_corrections",
        "layout_text_without_repeated_copyright_footer", "raw_layout_text",
    ]
    for field in fields:
        if isinstance(row.get(field), str):
            return field, row[field]
    raise ValueError(f"物理页{row.get('pdf_page')}没有可用的逐页文本字段")


def page_labels(key: str):
    if key == "main":
        document = read_json(DATA / "page-map.json")
        records = document.get("pages", document.get("page_map", []))
        if isinstance(records, dict):
            records = [{"pdf_page": int(k), "nominal_printed_page": v} if not isinstance(v, dict) else {"pdf_page": int(k), **v} for k, v in records.items()]
        labels = {}
        for row in records:
            number = int(row.get("pdf_page", row.get("physical_page")))
            label = next((row[k] for k in ["printed_page", "original_page", "printed_page_label", "nominal_printed_page", "label"] if row.get(k) is not None), "未分配")
            note = row.get("mapping_exception", row.get("mapping_note", row.get("note", "")))
            labels[number] = str(label) + ("；" + str(note) if note else "")
        return labels
    audit = read_json(DATA / "supplement-audit.json")
    adopted = audit["adopted_range"]
    first, last = adopted["pdf_pages"]
    offset = adopted["nominal_offset"]
    labels = {number: str(number + offset) for number in range(first, last + 1)}
    for row in audit.get("excluded_boundaries", []):
        if row.get("printed_page") is not None:
            labels[row["pdf_page"]] = str(row["printed_page"])
    return labels


def chinese_files(progress=None):
    found = {path.resolve() for path in BOOK.rglob("*.md") if re.search(r"(?:中文[）)]|中文)\.md$", path.name)}
    if isinstance(progress, dict):
        records = [progress.get("current_chapter", {})] + list(progress.get("chapters", []))
        for row in records:
            if not isinstance(row, dict):
                continue
            for key in ["file", "chinese_file", "markdown"]:
                value = row.get(key)
                if isinstance(value, str) and "英文" not in value and value.endswith(".md"):
                    path = path_from(value, BOOK)
                    if path.is_file() and path.is_relative_to(ROOT):
                        found.add(path)
    return sorted(found, key=lambda path: relative(path))


def page_anchors(text: str):
    result = []
    for match in ANCHOR.finditer(text):
        page = PAGE_ANCHOR.fullmatch(match[1])
        if page:
            result.append({
                "name": match[1], "source": "schram" if page[1] else "main",
                "page": int(page[2]), "start": match.start(), "end": match.end(),
                "line": text.count("\n", 0, match.start()) + 1,
            })
    return result


def paragraph_blocks(text: str):
    """Return complete blank-separated blocks and their character positions."""
    start = 0
    for separator in re.finditer(r"\n[ \t]*\n", text):
        end = separator.start()
        if text[start:end].strip():
            yield {"start": start, "end": end, "text": text[start:end]}
        start = separator.end()
    if text[start:].strip():
        yield {"start": start, "end": len(text), "text": text[start:]}


def footnotes(text: str):
    """Preserve each definition and all properly indented continuation lines."""
    lines = text.splitlines(keepends=True)
    offsets, offset = [], 0
    for line in lines:
        offsets.append(offset)
        offset += len(line)
    notes = []
    for index, line in enumerate(lines):
        match = re.match(r"^\[\^([^\]]+)\]:[ \t]*", line)
        if not match:
            continue
        end = index + 1
        while end < len(lines):
            if lines[end].startswith(("    ", "\t")):
                end += 1
                continue
            if not lines[end].strip():
                lookahead = end + 1
                while lookahead < len(lines) and not lines[lookahead].strip():
                    lookahead += 1
                if lookahead < len(lines) and lines[lookahead].startswith(("    ", "\t")):
                    end = lookahead
                    continue
            break
        stop = offsets[end] if end < len(offsets) else len(text)
        notes.append({
            "id": match[1], "start": offsets[index], "end": stop,
            "line": index + 1, "text": text[offsets[index]:stop].rstrip(),
        })
    return notes


def page_status(progress, path: Path, source: str, page: int) -> str:
    current = progress.get("current_chapter", {}) if isinstance(progress, dict) else {}
    if current.get("file") and path_from(current["file"], BOOK) == path:
        expected_source = "schram" if current.get("number") == 1 and "补译" in path.name else "main"
        if source == expected_source:
            full = current.get("translated_full_pdf_pages")
            if isinstance(full, list) and len(full) == 2 and full[0] <= page <= full[1]:
                return "进度记为完整译页；仍须按实际复核记录判断校订深度"
            if current.get("translated_partial_pdf_page") == page:
                return "进度记为部分译页；本页后续尚未译完"
    completed = progress.get("completed_chapters", []) if isinstance(progress, dict) else []
    for chapter in progress.get("chapters", []) if isinstance(progress, dict) else []:
        if chapter.get("number") not in completed:
            continue
        chapter_path = chapter.get("file", chapter.get("chinese_file"))
        if chapter_path and path_from(chapter_path, BOOK) != path:
            continue
        pages = chapter.get("main_source_pdf_pages")
        if source == "main" and isinstance(pages, list) and len(pages) == 2 and pages[0] <= page <= pages[1]:
            return "该章在进度中列为完成；校订深度见对应记录"
    return "已有译文定位；进度未明确将本页列为完整译页"
