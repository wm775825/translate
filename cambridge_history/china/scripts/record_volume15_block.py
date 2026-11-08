"""Record a checked main-source translation block without editing Chinese text.

Run from china. --dry-run validates and previews without writing any file.
Only the active, known main-source chapter can be recorded. A successful run
updates its progress, the one current-manuscript README paragraph, and its
stage review JSON. It does not mark a chapter complete or update any PDF.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote
import uuid

from volume15_io import (
    ROOT, BOOK, DATA, PROGRESS, ANCHOR, NOTE_REFERENCE,
    footnotes, page_anchors, path_from, relative,
)

README = BOOK / "README.md"
WORK = ROOT / "tmp/volume15/record-block"
LOCK = ROOT / "tmp/volume15/record-block.lock"


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def snapshot(path: Path, *, optional=False) -> dict:
    """Read twice and reject a file changing during either read."""
    path = path.resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"输入不得离开本书目录：{path}")
    if not path.exists():
        if optional:
            return {"path": path, "exists": False, "payload": None, "sha256": None}
        raise ValueError(f"缺少输入：{relative(path)}")
    before = path.stat()
    payload = path.read_bytes()
    middle = path.stat()
    again = path.read_bytes()
    after = path.stat()
    stamps = [(s.st_size, s.st_mtime_ns) for s in (before, middle, after)]
    if len(set(stamps)) != 1 or payload != again:
        raise ValueError(f"文件仍在写入，请保存完整分块后重试：{relative(path)}")
    return {"path": path, "exists": True, "payload": payload, "sha256": sha(payload)}


def text_of(record: dict) -> str:
    return record["payload"].decode("utf-8")


def json_of(record: dict, default=None):
    if not record["exists"]:
        return deepcopy(default)
    return json.loads(text_of(record))


def assert_unchanged(records: list[dict]) -> None:
    for record in records:
        actual = snapshot(record["path"], optional=not record["exists"])
        if actual["exists"] != record["exists"] or actual["sha256"] != record["sha256"]:
            raise ValueError(f"验证后输入已改变，未继续登记；请保存后重试：{relative(record['path'])}")


def validate_manuscript(text: str, chapter: int, first: int, full_end: int,
                        partial: int | None, notes_end: int, manuscript: Path) -> dict:
    anchors = page_anchors(text)
    if any(row["source"] != "main" for row in anchors):
        raise ValueError("当前主卷章节混入补充来源页锚，拒绝登记")
    sequence = [row["page"] for row in anchors]
    expected = list(range(first, (partial if partial is not None else full_end) + 1))
    if sequence != expected:
        raise ValueError(f"页锚必须恰好按顺序连续覆盖所申报范围；申报{expected[0]}—{expected[-1]}，实际{sequence}")
    anchor_ids = ANCHOR.findall(text)
    duplicates = [key for key, count in Counter(anchor_ids).items() if count != 1]
    if duplicates:
        raise ValueError(f"存在重复锚ID：{duplicates}")
    definitions = Counter(row["id"] for row in footnotes(text))
    references = Counter(NOTE_REFERENCE.findall(text))
    expected_ids = {f"c{chapter:02d}-{number}" for number in range(1, notes_end + 1)}
    if set(definitions) != expected_ids or any(count != 1 for count in definitions.values()):
        raise ValueError(f"原注定义须唯一且恰好为c{chapter:02d}-1至{notes_end}；缺少{sorted(expected_ids-set(definitions))}，额外{sorted(set(definitions)-expected_ids)}")
    if set(references) != set(definitions):
        raise ValueError(f"原注呼应与定义不对应；无定义{sorted(set(references)-set(definitions))}，无呼应{sorted(set(definitions)-set(references))}")
    if "\ufffd" in text or re.search(r"\(cid:\d+\)", text):
        raise ValueError("当前中文稿含替换字符或CID占位，须回原图处理后登记")
    image_snapshots = []
    images = []
    for target in re.findall(r"!\[[^\]]*\]\((<[^>]+>|[^)]+)\)", text):
        value = target.strip("<>")
        if value.startswith(("https://", "http://", "data:")):
            raise ValueError("图片须保存为本书内的本地资源后才能登记分块")
        image_path = path_from(unquote(value.split("#", 1)[0]), manuscript.parent)
        image = snapshot(image_path)
        image_snapshots.append(image)
        images.append({"target": value, "path": relative(image_path), "sha256": image["sha256"]})
    return {
        "pages": sequence, "anchor_count": len(anchors),
        "references": sum(references.values()), "definitions": len(definitions),
        "display_range": [1, notes_end] if notes_end else [],
        "images": images, "image_snapshots": image_snapshots,
    }


def current_paragraph(readme: str, filename: str, range_text: str, notes_end: int,
                      next_source: str) -> str:
    blocks = list(re.finditer(r"(?m)^当前维护稿：[^\n]*(?:\n(?![ \t]*\n)[^\n]*)*", readme))
    matching = [match for match in blocks if filename in match[0]]
    if len(matching) != 1:
        raise ValueError("README须恰有一段以“当前维护稿：”开头并链接当前章节；模板不符，拒绝整页改写")
    match = matching[0]
    block, count = re.subn(r"已译主卷物理.*?原注\s*\d+\s*[—–-]\s*\d+", range_text + f"，原注1—{notes_end}", match[0], count=1, flags=re.S)
    if count != 1:
        raise ValueError("README当前段未找到唯一的已译页范围与原注范围")
    block, count = re.subn(r"下一处[^。]*(?:。|$)", "下一处：" + next_source.rstrip("。") + "。", block, count=1)
    if count != 1:
        raise ValueError("README当前段未找到下一处说明，拒绝猜测替换范围")
    return readme[:match.start()] + block + readme[match.end():]


def prepare(args) -> tuple[dict, list[dict], dict[Path, bytes]]:
    progress_read = snapshot(PROGRESS)
    readme_read = snapshot(README)
    progress = json_of(progress_read)
    chapter_number = args.chapter if args.chapter is not None else progress.get("current_chapter", {}).get("number")
    current = progress.get("current_chapter", {})
    chapters = [row for row in progress.get("chapters", []) if row.get("number") == chapter_number]
    if len(chapters) != 1 or chapter_number != current.get("number"):
        raise ValueError("只可登记进度中当前正在翻译的已知章节；未知章或非当前章被拒绝")
    chapter = chapters[0]
    source_range = chapter.get("main_source_pdf_pages")
    if not isinstance(chapter_number, int) or chapter_number == 1 or not isinstance(source_range, list) or len(source_range) != 2 or chapter.get("same_edition_original_status") == "missing":
        raise ValueError("此工具只登记主卷现存正文，不登记缺失同版第1章或另版补译")
    completed = {row if isinstance(row, int) else row.get("number") for row in progress.get("completed_chapters", [])}
    if chapter_number in completed:
        raise ValueError("当前章已列为完成；本工具不得改变已完成章状态")
    for row in progress.get("chapters", []):
        if row.get("same_edition_original_status") == "missing" and row.get("number") in completed:
            raise ValueError("已有进度把缺失同版章计为完成，须先人工核对；工具不会静默改状态")
    if not current.get("file"):
        raise ValueError("当前章没有指定中文维护稿")
    manuscript = path_from(current["file"], BOOK)
    if re.match(rf"第0*{chapter_number}章", manuscript.name) is None or "英文" in manuscript.name or "补译" in manuscript.name:
        raise ValueError("当前维护源文件名与主卷当前章不一致")
    manuscript_read = snapshot(manuscript)
    if args.expect_markdown_sha256 and manuscript_read["sha256"] != args.expect_markdown_sha256.lower():
        raise ValueError("当前中文稿SHA256与--expect-markdown-sha256不同，拒绝登记")
    first, chapter_end = source_range
    if not first <= args.full_end <= chapter_end:
        raise ValueError(f"完整末页必须位于当前章主源范围{first}—{chapter_end}")
    if args.partial_page is not None:
        if args.partial_page != args.full_end + 1 or args.partial_page > chapter_end:
            raise ValueError("部分页必须紧接完整末页且仍在本章范围内")
        if not args.partial_end_source or not args.partial_end_source.strip():
            raise ValueError("申报部分页时必须提供--partial-end-source原句终点")
        if args.last_source_sentence and args.last_source_sentence != args.partial_end_source:
            raise ValueError("部分页终点与最后完成原句不一致")
    elif args.partial_end_source:
        raise ValueError("没有部分页时不得提供部分页终点")
    previous_full = current.get("translated_full_pdf_pages")
    if isinstance(previous_full, list) and len(previous_full) == 2 and args.full_end < previous_full[1]:
        raise ValueError("完整末页早于现有进度，拒绝回退登记")
    previous_partial = current.get("translated_partial_pdf_page")
    if isinstance(previous_partial, int) and (args.partial_page if args.partial_page is not None else args.full_end) < previous_partial:
        raise ValueError("本轮末页早于现有部分译页，拒绝回退登记")
    previous_notes = current.get("notes_translated")
    if isinstance(previous_notes, list) and len(previous_notes) == 2 and args.notes_end < previous_notes[1]:
        raise ValueError("原注末号早于现有进度，拒绝回退登记")
    if args.notes_end < 1 or not args.next_source.strip() or not args.review.strip():
        raise ValueError("此登记工具的原注末号须为正数，下一处和复核说明不得为空")
    structure = validate_manuscript(text_of(manuscript_read), chapter_number, first, args.full_end, args.partial_page, args.notes_end, manuscript)
    mapping_read = snapshot(DATA / "page-map.json")
    mapping = json_of(mapping_read)
    if mapping.get("source_sha256") != progress.get("source", {}).get("sha256"):
        raise ValueError("页码映射与进度所绑定的原书身份不同")
    labels = {row["pdf_page"]: str(row["nominal_printed_page"]) for row in mapping["pages"]}
    for number in (first, args.full_end, args.partial_page):
        if number is not None and number not in labels:
            raise ValueError(f"页码映射没有物理页{number}")
    now = datetime.now(timezone(timedelta(hours=8)))
    date = args.date or now.date().isoformat()
    range_text = f"已译主卷物理{first}—{args.full_end}页／原书{labels[first]}—{labels[args.full_end]}页"
    if args.partial_page is not None:
        range_text += f"，另译物理{args.partial_page}页／原书{labels[args.partial_page]}页开头部分"
    new_readme = current_paragraph(text_of(readme_read), current["file"], range_text, args.notes_end, args.next_source)
    new_progress = deepcopy(progress)
    new_current = new_progress["current_chapter"]
    new_current.update({
        "translated_full_pdf_pages": [first, args.full_end],
        "translated_partial_pdf_page": args.partial_page,
        "partial_page_end": args.partial_end_source if args.partial_page is not None else None,
        "last_source_sentence": args.partial_end_source if args.partial_page is not None else args.last_source_sentence,
        "notes_translated": [1, args.notes_end] if args.notes_end else [],
        "next_source": args.next_source, "review": args.review,
        "markdown_sha256": manuscript_read["sha256"],
    })
    new_progress["updated"] = date
    partial_label = f"及{args.partial_page}页部分" if args.partial_page is not None else ""
    target_chapter = next(row for row in new_progress["chapters"] if row["number"] == chapter_number)
    target_chapter["translation_status"] = f"已译主源{first}—{args.full_end}页{partial_label}；原注1—{args.notes_end}；仍在推进"
    if isinstance(new_progress.get("stage_scope"), str) and "当前维护稿" in new_progress["stage_scope"]:
        new_progress["stage_scope"] = re.sub(r"当前维护稿.*$", f"当前维护稿已另行推进至第{chapter_number}章主卷PDF{args.partial_page if args.partial_page is not None else args.full_end}页" + ("部分。" if args.partial_page is not None else "。"), new_progress["stage_scope"])
    for key in ("stage_pdf", "formal_pdf", "completed_chapters", "content_complete_chapters", "completed_supplements", "pending_chapters"):
        if new_progress.get(key) != progress.get(key):
            raise ValueError(f"内部错误：登记不得改变{key}")
    old_other_chapters = [row for row in progress["chapters"] if row["number"] != chapter_number]
    new_other_chapters = [row for row in new_progress["chapters"] if row["number"] != chapter_number]
    if new_other_chapters != old_other_chapters:
        raise ValueError("内部错误：登记不得改变其他章节（含第1章补译）状态")
    report_path = ROOT / f"reports/volume15/第{chapter_number}章阶段校核.json"
    report_read = snapshot(report_path, optional=True)
    report = json_of(report_read, {})
    if report.get("markdown") and path_from(report["markdown"]) != manuscript:
        raise ValueError("既有章节校核记录指向其他维护源，拒绝覆盖")
    new_report = deepcopy(report)
    if report.get("markdown_sha256") and report["markdown_sha256"] != manuscript_read["sha256"]:
        history = list(new_report.get("recorded_review_history", []))
        old = {key: report.get(key) for key in ("date", "markdown_sha256", "full_pdf_pages", "partial_pdf_page", "partial_page_end", "content_review", "next")}
        if not history or history[-1] != old:
            history.append(old)
        new_report["recorded_review_history"] = history
    new_report.update({
        "date": date, "status": report.get("status", f"第{chapter_number}章阶段译稿，原章未完成"),
        "markdown": relative(manuscript), "markdown_sha256": manuscript_read["sha256"],
        "full_pdf_pages": [first, args.full_end], "partial_pdf_page": args.partial_page,
        "partial_page_end": args.partial_end_source if args.partial_page is not None else None,
        "notes": {"references": structure["references"], "definitions": structure["definitions"], "display_range": structure["display_range"], "missing": []},
        "anchors": {"count": structure["anchor_count"], "range": [first, structure["pages"][-1]], "ordered_unique": True},
        "content_review": args.review, "next": args.next_source,
        "independent_professional_review": False, "formal_pdf": False,
        "automatic_structure_check": {"tool": "scripts/record_volume15_block.py", "checked_at": now.isoformat(), "local_images": structure["images"], "limits": "只验证申报范围的结构及身份；不据页锚、注数或参数宣称语义完整或独立专业精校。"},
    })
    def encode(value):
        return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    updates = {PROGRESS: encode(new_progress), README: new_readme.encode("utf-8"), report_path: encode(new_report)}
    watched = [progress_read, readme_read, manuscript_read, mapping_read, report_read] + structure["image_snapshots"]
    summary = {"chapter": chapter_number, "markdown": relative(manuscript), "markdown_sha256": manuscript_read["sha256"], "full_pdf_pages": [first, args.full_end], "partial_pdf_page": args.partial_page, "notes": structure["display_range"], "anchors": structure["anchor_count"], "images": len(structure["images"]), "updates": [relative(path) for path in updates], "stage_pdf_changed": False, "completion_states_changed": False}
    return summary, watched, updates


def commit_updates(summary: dict, watched: list[dict], updates: dict[Path, bytes]) -> None:
    token = uuid.uuid4().hex
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as error:
        raise ValueError(f"另一次登记尚未结束；请核对项目内锁文件后重试：{relative(LOCK)}") from error
    folder = WORK / token
    journal = folder / "transaction.json"
    state = {"token": token, "status": "prepared", "summary": summary, "replaced": []}
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(token)
        folder.mkdir(parents=True, exist_ok=False)
        pending = []
        for number, (target, payload) in enumerate(updates.items(), 1):
            temporary = folder / f"{number:02d}-{target.name}.pending"
            temporary.write_bytes(payload)
            pending.append((temporary, target))
        journal.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        assert_unchanged(watched)
        for temporary, target in pending:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temporary, target)
            state["replaced"].append(relative(target))
            journal.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        unchanged_inputs = [record for record in watched if record["path"] not in updates]
        assert_unchanged(unchanged_inputs)
        for target, payload in updates.items():
            if target.read_bytes() != payload:
                raise ValueError(f"登记期间输出被其他写入改变：{relative(target)}")
        state["status"] = "committed"
        journal.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        state["status"] = "interrupted; inspect replaced paths before retrying"
        if folder.exists():
            journal.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"登记未完整结束；项目内事务记录：{relative(journal)}", file=sys.stderr)
        raise
    finally:
        if LOCK.is_file() and LOCK.read_text(encoding="utf-8") == token:
            LOCK.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chapter", type=int, help="须与进度中的已知当前主卷章相同；默认读取当前章")
    parser.add_argument("--full-end", required=True, type=int, help="已完整译完的主源物理末页")
    parser.add_argument("--partial-page", type=int, help="可选部分译页，必须为完整末页加1")
    parser.add_argument("--partial-end-source", help="部分译页最后完成的英文原句/原句片段")
    parser.add_argument("--last-source-sentence", help="无部分页时可记最后完成原句；不提供则清除旧原句")
    parser.add_argument("--notes-end", required=True, type=int, help="已译原注末号；须与维护稿实际定义及呼应一致")
    parser.add_argument("--next-source", required=True, help="下一处来源定位及接续原文")
    parser.add_argument("--review", required=True, help="本轮实际完成的原文回看及中文复核范围说明")
    parser.add_argument("--expect-markdown-sha256", help="可选的保存后维护稿哈希；不一致即拒绝")
    parser.add_argument("--date", help="登记日期YYYY-MM-DD；默认上海时区当日")
    parser.add_argument("--dry-run", action="store_true", help="只验证及预览，不更新或生成文件")
    args = parser.parse_args()
    if args.date:
        try:
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            parser.error("--date须为YYYY-MM-DD")
    summary, watched, updates = prepare(args)
    assert_unchanged(watched)
    if not args.dry_run:
        commit_updates(summary, watched, updates)
    print(json.dumps({"dry_run": args.dry_run, **summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"分块登记拒绝：{error}", file=sys.stderr)
        raise SystemExit(1)
