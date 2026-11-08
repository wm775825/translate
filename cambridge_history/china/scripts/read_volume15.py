"""Read a few complete extracted pages and optionally the same Chinese passage.

Run from china (paths are nevertheless resolved relative to this script):
  python -X utf8 scripts/read_volume15.py --source schram 144 146 --zh
  python -X utf8 scripts/read_volume15.py --source main 29 31

The page arguments are source PDF physical pages, not printed Chinese pages.
This tool never changes source data, Chinese manuscripts or progress records.
"""
from __future__ import annotations

import argparse
import re
import sys

from volume15_io import (
    ROOT, PROGRESS, ANCHOR, NOTE_REFERENCE, chinese_files, digest, footnotes,
    page_anchors, page_labels, page_status, paragraph_blocks, path_from,
    read_json, relative, source_document, source_text,
)


def chinese_passages(source, first, last, progress):
    requested = set(range(first, last + 1))
    found = set()
    for path in chinese_files(progress):
        text = path.read_text(encoding="utf-8")
        notes = footnotes(text)
        body_end = min((note["start"] for note in notes), default=len(text))
        body = text[:body_end]
        anchors = page_anchors(body)
        matching = [anchor for anchor in anchors if anchor["source"] == source and anchor["page"] in requested]
        if not matching:
            continue
        intervals = []
        for anchor in matching:
            found.add(anchor["page"])
            next_anchor = next((candidate for candidate in anchors if candidate["start"] > anchor["start"]), None)
            intervals.append((anchor["start"], next_anchor["start"] if next_anchor else len(body)))
        selected = [block for block in paragraph_blocks(body) if any(block["end"] > start and block["start"] < end for start, end in intervals)]
        print(f"\n===== 当前中文：{relative(path)} =====")
        print(f"Markdown SHA256: {digest(path)}")
        for anchor in matching:
            print(f"{anchor['name']}：{page_status(progress, path, source, anchor['page'])}")
        if selected:
            boundary = selected[0]["start"]
            context = {}
            for heading in re.finditer(r"(?m)^(#{1,4}) ([^\n]+)", body[:boundary]):
                level = len(heading[1])
                context = {key: value for key, value in context.items() if key < level}
                context[level] = heading[2]
            if context:
                print("上文标题：" + " / ".join(context.values()))
            print("【完整段落显示；起止页的跨页接续可能包含相邻页文字，不能据此增加已译页数】\n")
            selected_text = "\n\n".join(block["text"].strip() for block in selected)
            # A trailing notes heading is navigation, not translated page text.
            selected_text = re.sub(r"\n*^#{1,4} 原注\s*$", "", selected_text, flags=re.M)
            print(selected_text)
            wanted = list(dict.fromkeys(NOTE_REFERENCE.findall(selected_text)))
            note_map = {note["id"]: note for note in notes}
            if wanted:
                print("\n----- 上述中文段落所引原注（含续段） -----\n")
                for nid in wanted:
                    print(note_map[nid]["text"] if nid in note_map else f"【缺少原注定义：{nid}】")
                    print()
    for page in sorted(requested - found):
        print(f"\n【未译定位】{source} PDF物理{page}页：当前中文稿没有对应页锚，不能据相邻页或提取稿计为已译。")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["main", "schram"], default="main")
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int, nargs="?")
    parser.add_argument("--zh", action="store_true", help="同时显示同页中文完整段落、原注及未译页提示")
    parser.add_argument("--raw", action="store_true", help="改读保留的原始提取字段；默认优先已记录修复")
    parser.add_argument("--max-pages", type=int, default=8, help="一次完整打印的页数上限；默认8，不截断页内文字")
    args = parser.parse_args()
    last = args.end if args.end is not None else args.start
    if args.start < 1 or last < args.start:
        parser.error("页码必须为正数，末页不得早于起页")
    if args.max_pages < 1 or last - args.start + 1 > args.max_pages:
        parser.error("范围超过 --max-pages；请缩小范围，或明确提高上限。未输出任何被截断页面。")
    data_path, document, rows = source_document(args.source)
    if last > document["physical_page_count"] or any(page not in rows for page in range(args.start, last + 1)):
        parser.error("所请求的物理页不在逐页JSON中")
    source_path = path_from(document["source_file"])
    actual_hash = digest(source_path)
    if actual_hash != document["source_sha256"]:
        raise ValueError("逐页数据绑定的SHA256与实际原书不一致；停止读取，先核对来源身份")
    labels = page_labels(args.source)
    print(f"来源：{relative(source_path)}")
    print(f"源PDF SHA256: {actual_hash}")
    print(f"逐页数据：{relative(data_path)}；SHA256: {digest(data_path)}")
    layer = document.get("recorded_correction_layer", {})
    if layer.get("applies_to_this_source") and layer.get("data_file"):
        correction_path = path_from(layer["data_file"])
        if not correction_path.is_file() or digest(correction_path) != layer.get("data_sha256"):
            print("【注意】修复数据已改变或缺失；逐页JSON仍只包含其生成时记录的修复，需核对后重提取。")
    print("仅按字段读取；未记录的提取错误、脚注和图表阅读顺序仍须对照原图。")
    for number in range(args.start, last + 1):
        row = rows[number]
        field, text = source_text(row, args.raw)
        print(f"\n===== {args.source} PDF物理{number}页；原书页 {labels.get(number, '映射未记录')} =====")
        print(f"字段：{field}；本页修复ID：{', '.join(row.get('applied_correction_ids', [])) or '无'}\n")
        print(text, end="" if text.endswith("\n") else "\n")
        if not text.strip():
            print("【提取文字为空；不能仅据此判定原图空白或原文缺失】")
    if args.zh:
        progress = read_json(PROGRESS) if PROGRESS.is_file() else {}
        chinese_passages(args.source, args.start, last, progress)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        print(f"读取失败：{error}", file=sys.stderr)
        raise SystemExit(1)
