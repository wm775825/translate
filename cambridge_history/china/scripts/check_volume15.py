"""Read-only structural/progress check for all current volume 15 Chinese files.

Run from china:
  python -X utf8 scripts/check_volume15.py

The report binds actual source PDFs, Chinese files, progress, README and any
stage PDF/build record used. It never updates those inputs or historical
reports. Each default report has a new name in tmp/volume15/checks.
This check does not assess semantic translation accuracy or visual quality.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from volume15_io import (
    ROOT, BOOK, DATA, PROGRESS, ANCHOR, NOTE_REFERENCE,
    chinese_files, digest, footnotes, page_anchors, path_from, relative,
    source_json_path,
)

GENERATOR = "scripts/check_volume15.py"


class Check:
    def __init__(self):
        self.bound = {}
        self.findings = []

    def finding(self, severity, code, message, **details):
        self.findings.append({"severity": severity, "code": code, "message": message, **details})

    def bind(self, path, role, text=False):
        path = path.resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError(f"检查输入不得离开本书目录：{path}")
        if not path.is_file():
            self.finding("error", "missing_file", "记录引用的文件不存在", path=relative(path), role=role)
            return None
        before = path.stat()
        payload = path.read_bytes() if text else None
        checksum = hashlib.sha256(payload).hexdigest() if payload is not None else digest(path)
        after = path.stat()
        if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
            self.finding("warning", "input_changed_while_reading", "检查期间文件发生变化，应在当前分块保存后重新运行", path=relative(path))
        key = relative(path)
        record = self.bound.setdefault(key, {"path": key, "sha256": checksum, "bytes": after.st_size, "roles": []})
        if role not in record["roles"]:
            record["roles"].append(role)
        if record["sha256"] != checksum:
            self.finding("warning", "input_changed_during_check", "同一轮检查中所读文件身份改变，应重新检查", path=key)
        return payload.decode("utf-8") if text else record

    def json(self, path, role):
        text = self.bind(path, role, text=True)
        if text is None:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            self.finding("error", "invalid_json", "JSON无法完整读取；若正在保存，请保存完成后重试", path=relative(path), detail=str(error))
            return None


def chapter_number(path):
    match = re.match(r"第0*(\d+)章", path.name)
    return int(match[1]) if match else None


def source_checks(check, progress):
    sources = {}
    for key, progress_key in [("main", "source"), ("schram", "supplement")]:
        identity = progress.get(progress_key, {})
        data_path = source_json_path(key)
        data = check.json(data_path, f"{key}_page_data")
        if not isinstance(data, dict):
            continue
        path = path_from(identity["file"], BOOK) if identity.get("file") else path_from(data["source_file"])
        actual = check.bind(path, f"{key}_source_pdf")
        if actual is None:
            continue
        expected = identity.get("sha256")
        if expected and actual["sha256"] != expected:
            check.finding("error", "source_pdf_hash_mismatch", "实际原书与翻译进度记录身份不一致", source=key, path=relative(path), recorded=expected, actual=actual["sha256"])
        if data.get("source_sha256") != actual["sha256"]:
            check.finding("error", "extraction_source_hash_mismatch", "逐页提取数据绑定了不同的原书身份", source=key, data=relative(data_path))
        pages = data.get("pages", [])
        page_numbers = [row.get("pdf_page") for row in pages]
        physical_count = data.get("physical_page_count")
        if page_numbers != list(range(1, len(pages) + 1)) or physical_count != len(pages):
            check.finding("error", "page_data_sequence", "逐页数据的物理页顺序、唯一性或总数不一致", source=key)
        if identity.get("pages") and identity["pages"] != physical_count:
            check.finding("error", "progress_source_page_count", "进度页数与已绑定来源的逐页总数不一致", source=key, recorded=identity["pages"], data=physical_count)
        layer = data.get("recorded_correction_layer", {})
        if layer.get("applies_to_this_source") and layer.get("data_file"):
            layer_path = path_from(layer["data_file"])
            correction_record = check.bind(layer_path, "recorded_extraction_corrections")
            if correction_record and correction_record["sha256"] != layer.get("data_sha256"):
                check.finding("warning", "correction_layer_outdated", "人工修复数据已更新，逐页JSON仍为旧修复层，应核对后重提取", source=key)
        sources[key] = {"path": relative(path), "sha256": actual["sha256"], "physical_pages": physical_count, "page_data": relative(data_path)}
    mapping = check.json(DATA / "page-map.json", "main_page_mapping")
    if isinstance(mapping, dict) and "main" in sources and mapping.get("source_sha256") != sources["main"]["sha256"]:
        check.finding("error", "page_map_source_hash_mismatch", "主页码映射绑定了不同的PDF身份")
    return sources


def manuscript_checks(check, progress, sources):
    files, all_anchors, all_refs, all_defs = [], defaultdict(list), defaultdict(list), defaultdict(list)
    for path in chinese_files(progress):
        text = check.bind(path, "chinese_editing_source", text=True)
        if text is None:
            continue
        anchors = page_anchors(text)
        notes = footnotes(text)
        refs = Counter(NOTE_REFERENCE.findall(text))
        defs = Counter(note["id"] for note in notes)
        anchors_by_source = {}
        for match in ANCHOR.finditer(text):
            all_anchors[match[1]].append({"file": relative(path), "line": text.count("\n", 0, match.start()) + 1})
        for key in ["main", "schram"]:
            sequence = [anchor["page"] for anchor in anchors if anchor["source"] == key]
            if not sequence:
                continue
            anchors_by_source[key] = {"first": min(sequence), "last": max(sequence), "count": len(sequence), "pages": sequence}
            if sequence != sorted(sequence):
                check.finding("error", "source_anchor_order", "同一中文稿的来源页锚未按物理页递增", file=relative(path), source=key, sequence=sequence)
            page_count = sources.get(key, {}).get("physical_pages")
            invalid = [number for number in sequence if number < 1 or (page_count and number > page_count)]
            if invalid:
                check.finding("error", "source_anchor_out_of_range", "来源页锚超出实际源PDF范围", file=relative(path), source=key, pages=invalid)
            if key == "schram":
                adopted = progress.get("supplement", {}).get("pdf_pages", [105, 203])
                outside = [number for number in sequence if not adopted[0] <= number <= adopted[1]]
                if outside:
                    check.finding("error", "supplement_anchor_outside_adopted_range", "补译页锚进入了未授权纳入本章的专著部分", file=relative(path), pages=outside)
            gaps = sorted(set(range(min(sequence), max(sequence) + 1)) - set(sequence))
            if gaps:
                check.finding("warning", "source_anchor_gap", "当前译稿首末页之间有物理页无锚，须区分漏页与有记录的例外", file=relative(path), source=key, pages=gaps)
        for nid in refs:
            all_refs[nid].append({"file": relative(path), "count": refs[nid]})
        for note in notes:
            all_defs[note["id"]].append({"file": relative(path), "line": note["line"]})
        if "\ufffd" in text:
            check.finding("error", "replacement_character_in_chinese", "中文维护稿含Unicode替换字符，应回原文核对", file=relative(path))
        if re.search(r"\(cid:\d+\)", text):
            check.finding("warning", "cid_placeholder_in_chinese", "中文维护稿含CID提取占位，需回原图核对", file=relative(path))
        local_images = []
        for target in re.findall(r"!\[[^\]]*\]\((<[^>]+>|[^)]+)\)", text):
            value = target.strip("<>")
            if value.startswith(("https://", "http://", "data:")):
                continue
            image_path = path_from(unquote(value.split("#", 1)[0]), path.parent)
            if not image_path.is_relative_to(ROOT):
                check.finding("error", "manuscript_image_outside_book", "中文稿图片链接离开本书目录", file=relative(path), target=value)
                continue
            image_record = check.bind(image_path, "manuscript_local_image")
            local_images.append({"target": value, "path": relative(image_path), "exists": image_record is not None})
        files.append({
            "path": relative(path), "number": chapter_number(path),
            "sha256": check.bound[relative(path)]["sha256"],
            "source_anchors": anchors_by_source, "anchor_count": len(anchors),
            "note_definitions": len(notes), "note_definition_ids": list(defs),
            "note_references": sum(refs.values()), "note_reference_ids": dict(refs),
            "continued_note_definitions": [note["id"] for note in notes if re.search(r"\n[ \t]*\n[ \t]{4}", note["text"])],
            "local_images": local_images,
        })
    if not files:
        check.finding("warning", "no_chinese_manuscripts", "未找到当前中文分章维护稿")
    for name, locations in all_anchors.items():
        if len(locations) > 1:
            check.finding("error", "duplicate_anchor", "中文维护稿中页锚或其他锚ID重复", anchor=name, locations=locations)
    for nid, locations in all_defs.items():
        if len(locations) > 1:
            check.finding("error", "duplicate_note_definition", "原注ID定义重复", note=nid, locations=locations)
    for nid in sorted(set(all_refs) - set(all_defs)):
        check.finding("error", "undefined_note_reference", "原注呼应没有定义", note=nid, locations=all_refs[nid])
    for nid in sorted(set(all_defs) - set(all_refs)):
        check.finding("warning", "unreferenced_note_definition", "原注有定义但无可见呼应；须核原图并记录例外，不能自行补造原编号", note=nid, locations=all_defs[nid])
    return files


def progress_checks(check, progress, manuscripts):
    current = progress.get("current_chapter", {})
    current_path = path_from(current["file"], BOOK) if current.get("file") else None
    item = next((row for row in manuscripts if current_path and row["path"] == relative(current_path)), None)
    if current_path and item is None:
        check.finding("error", "current_chapter_file_missing", "进度指定的当前中文维护稿未找到", path=relative(current_path))
    if item:
        if current.get("markdown_sha256") and current["markdown_sha256"] != item["sha256"]:
            check.finding("warning", "progress_markdown_hash_outdated", "中文稿已改变，进度的维护源哈希尚未同步；分块完成后更新", path=item["path"], recorded=current["markdown_sha256"], actual=item["sha256"])
        source = "schram" if current.get("number") == 1 and "补译" in current_path.name else "main"
        actual_pages = set(item["source_anchors"].get(source, {}).get("pages", []))
        complete = current.get("translated_full_pdf_pages")
        if isinstance(complete, list) and len(complete) == 2:
            missing = sorted(set(range(complete[0], complete[1] + 1)) - actual_pages)
            if missing:
                check.finding("error", "claimed_full_pages_without_anchors", "进度列为完整译页，但中文稿缺相应页锚", source=source, pages=missing)
        partial = current.get("translated_partial_pdf_page")
        if partial is not None and partial not in actual_pages:
            check.finding("error", "claimed_partial_page_without_anchor", "进度列为部分译页，但中文稿无该页锚", source=source, page=partial)
        if isinstance(complete, list) and len(complete) == 2 and isinstance(partial, int) and partial <= complete[1]:
            check.finding("error", "full_and_partial_page_overlap", "同一来源页同时被计为完整与部分完成", page=partial)
        notes_range = current.get("notes_translated")
        if isinstance(notes_range, list) and len(notes_range) == 2 and all(isinstance(number, int) for number in notes_range):
            actual_notes = {int(nid.rsplit("-", 1)[-1]) for nid in item["note_definition_ids"] if nid.rsplit("-", 1)[-1].isdigit()}
            expected_notes = set(range(notes_range[0], notes_range[1] + 1))
            if actual_notes != expected_notes:
                check.finding("warning", "progress_note_range_outdated", "进度所记原注范围与当前章定义不一致；已保存分块后核对更新", recorded=notes_range, missing=sorted(expected_notes - actual_notes), additional=sorted(actual_notes - expected_notes))
    completed = {number if isinstance(number, int) else number.get("number") for number in progress.get("completed_chapters", [])}
    pending = set(progress.get("pending_chapters", []))
    if completed & pending:
        check.finding("error", "chapter_completed_and_pending", "同一章同时列为完成和待译", chapters=sorted(completed & pending))
    by_number = {row["number"]: row for row in manuscripts if row["number"] is not None}
    for number in completed:
        if number is not None and number not in by_number:
            check.finding("error", "completed_chapter_without_manuscript", "进度列为完成的章节没有中文维护稿", chapter=number)
    for chapter in progress.get("chapters", []):
        number = chapter.get("number")
        if number in completed and chapter.get("same_edition_original_status") == "missing":
            check.finding("error", "missing_same_edition_chapter_marked_complete", "同版原章仍缺失，不能以另版补译计入completed_chapters；补译须单列completed_supplements", chapter=number)
        if number not in completed or number not in by_number:
            continue
        page_range = chapter.get("main_source_pdf_pages")
        if isinstance(page_range, list) and len(page_range) == 2:
            actual = set(by_number[number]["source_anchors"].get("main", {}).get("pages", []))
            missing = sorted(set(range(page_range[0], page_range[1] + 1)) - actual)
            if missing:
                check.finding("error", "completed_chapter_anchor_coverage", "完成章节的物理页锚未覆盖记录的来源范围", chapter=number, pages=missing)
    supplement_paths = set()
    for supplement in progress.get("completed_supplements", []):
        if not isinstance(supplement, dict) or not supplement.get("file"):
            check.finding("error", "completed_supplement_without_file", "已完成补译没有指定中文维护源")
            continue
        supplement_path = path_from(supplement["file"], BOOK)
        name = relative(supplement_path)
        if name in supplement_paths:
            check.finding("error", "duplicate_completed_supplement", "同一补译维护源在已完成补译中重复计数", file=name)
        supplement_paths.add(name)
        source_item = next((row for row in manuscripts if row["path"] == name), None)
        if source_item is None:
            check.finding("error", "completed_supplement_without_manuscript", "已完成补译未找到对应中文维护稿", file=name)
            continue
        if supplement.get("markdown_sha256") and supplement["markdown_sha256"] != source_item["sha256"]:
            check.finding("warning", "completed_supplement_hash_outdated", "已完成补译的维护稿哈希与进度记录不同，须核对当前修订范围", file=name)
        page_range = supplement.get("pdf_pages")
        if isinstance(page_range, list) and len(page_range) == 2:
            actual = set(source_item["source_anchors"].get("schram", {}).get("pages", []))
            missing = sorted(set(range(page_range[0], page_range[1] + 1)) - actual)
            if missing:
                check.finding("error", "completed_supplement_anchor_coverage", "已完成补译的页锚未覆盖其单列来源范围", file=name, pages=missing)
        if isinstance(supplement.get("notes"), int):
            expected = set(range(1, supplement["notes"] + 1))
            actual = {int(nid.rsplit("-", 1)[-1]) for nid in source_item["note_definition_ids"] if nid.rsplit("-", 1)[-1].isdigit()}
            if expected != actual:
                check.finding("error", "completed_supplement_note_coverage", "已完成补译的原注范围与单列记录不一致", file=name, missing=sorted(expected - actual), additional=sorted(actual - expected))
        chapter = next((row for row in progress.get("chapters", []) if row.get("number") == supplement.get("chapter", supplement.get("number"))), {})
        if supplement.get("same_edition_original_restored") and chapter.get("same_edition_original_status") == "missing":
            check.finding("error", "supplement_original_restoration_conflict", "补译声称恢复了同版原章，但章节来源仍记为缺失", file=name)
    return item


def stage_checks(check, progress):
    stage = progress.get("stage_pdf")
    if not isinstance(stage, dict) or not stage.get("pdf"):
        if progress.get("formal_pdf"):
            return None
        check.finding("info", "no_stage_pdf_recorded", "进度尚无阶段PDF；不影响继续翻译")
        return None
    path = path_from(stage["path_from_progress"], BOOK) if stage.get("path_from_progress") else path_from(stage["pdf"])
    actual = check.bind(path, "stage_pdf")
    if actual is None:
        return None
    if stage.get("sha256") and stage["sha256"] != actual["sha256"]:
        check.finding("error", "stage_pdf_hash_mismatch", "阶段PDF已改变，不能沿用所记自动和视觉核验结论", recorded=stage["sha256"], actual=actual["sha256"])
    if stage.get("bytes") and stage["bytes"] != actual["bytes"]:
        check.finding("error", "stage_pdf_byte_count_mismatch", "阶段PDF字节数与进度不一致")
    candidates = [path.with_suffix(".build.json"), ROOT / "reports/volume15/阶段PDF构建清单.json"]
    manifest = None
    manifest_path = None
    for candidate in candidates:
        if candidate.is_file():
            trial = check.json(candidate, "stage_build_manifest")
            if isinstance(trial, dict) and trial.get("sha256") == actual["sha256"]:
                manifest, manifest_path = trial, candidate
                break
    if manifest is None:
        check.finding("warning", "no_matching_stage_build_manifest", "没有找到与实际阶段PDF哈希一致的构建清单")
        return {"path": relative(path), "sha256": actual["sha256"], "freshness": "unknown"}
    stale = []
    for item in manifest.get("inputs", []):
        input_path = path_from(item["path"])
        current = check.bind(input_path, "stage_manifest_input_current_identity")
        if current is None or current["sha256"] != item.get("sha256"):
            stale.append(item["path"])
    if stale:
        declared = stage.get("translation_current") is False
        check.finding("info" if declared else "error", "stage_pdf_stale_as_declared" if declared else "stage_pdf_stale_but_not_declared", "阶段PDF未包含当前最新译文；旧版核验只适用于其原范围", changed_inputs=stale, explicit_stale_notice=declared)
    elif stage.get("translation_current") is False:
        check.finding("info", "stage_pdf_marked_stale_without_input_drift", "PDF输入当前一致，但进度仍标记过期；核验及其他依赖是否完成须人工确认")
    # The top-level stage_scope is a progress summary and may also describe a
    # later chapter. Only the PDF's own scope is compared to its build snapshot.
    if manifest.get("scope") and stage.get("scope") and manifest["scope"] != stage["scope"]:
        check.finding("warning", "stage_scope_disagrees", "阶段PDF自身范围说明与其实际构建清单不一致")
    input_names = {relative(path_from(item["path"])) for item in manifest.get("inputs", [])}
    current_file = progress.get("current_chapter", {}).get("file")
    current_name = relative(path_from(current_file, BOOK)) if current_file else None
    includes_current = current_name in input_names if current_name else None
    if includes_current is False:
        check.finding("info", "stage_pdf_excludes_current_chapter", "阶段PDF只覆盖清单中的已核验范围，当前在译章未收入其中；这不等于其已收录译文过期", current_chapter=current_name, stage_inputs=sorted(input_names))
    qa_path = path.with_suffix(".qa.json")
    if qa_path.is_file():
        qa = check.json(qa_path, "stage_automatic_qa")
        if isinstance(qa, dict) and qa.get("sha256") != actual["sha256"]:
            check.finding("warning", "stage_qa_hash_mismatch", "阶段自动QA报告绑定的不是当前实际PDF")
        elif isinstance(qa, dict) and not qa.get("passed"):
            check.finding("error", "stage_qa_failed", "当前阶段PDF的自动检查报告未通过")
    return {"path": relative(path), "sha256": actual["sha256"], "manifest": relative(manifest_path), "freshness": "outdated" if stale else "input_hashes_current", "changed_inputs": stale, "includes_current_chapter": includes_current, "stage_input_files": sorted(input_names), "scope": manifest.get("scope")}


def formal_checks(check, progress, manuscripts):
    formal = progress.get("formal_pdf")
    if not isinstance(formal, dict):
        return None
    pdf = path_from(formal["path"])
    if not pdf.is_relative_to(ROOT / "output/pdf"):
        check.finding("error", "formal_pdf_path", "正式阅读版须位于本书output/pdf", path=relative(pdf))
    actual = check.bind(pdf, "formal_pdf")
    if not actual:
        return None
    if any(formal.get(k) != actual[k] for k in ("sha256", "bytes")):
        check.finding("error", "formal_pdf_identity", "正式PDF已改变，须重新核验", recorded=formal.get("sha256"), actual=actual["sha256"])
    report_path = path_from(formal["review_record"])
    report = check.json(report_path, "formal_pdf_review")
    if not isinstance(report, dict):
        return actual
    if check.bound[relative(report_path)]["sha256"] != formal.get("review_record_sha256"):
        check.finding("error", "formal_pdf_review_changed", "正式PDF校核记录与进度身份不符")
    if (report.get("formal_pdf") != {k: formal[k] for k in ("path", "pages", "bytes", "sha256")}
        or not report.get("automatic", {}).get("passed")
        or not report.get("visual", {}).get("passed")):
        check.finding("error", "formal_pdf_review_incomplete", "正式PDF的自动和视觉校核须绑定当前同一成品")
    for item in report.get("inputs", []):
        bound = check.bound.get(item["path"])
        if not bound or bound["sha256"] != item["sha256"]:
            check.finding("error", "formal_pdf_input_changed", "正式PDF的中文维护稿已改变，须重新构建核验", path=item["path"])
    if {item["path"] for item in report.get("inputs", [])} != {item["path"] for item in manuscripts}:
        check.finding("error", "formal_pdf_input_scope", "正式PDF的构建来源与本卷维护稿范围不一致")
    for key in ("collection", "reading_page_map"):
        item = report[key]
        bound = check.bind(path_from(item["path"]), key)
        if bound and bound["sha256"] != item["sha256"]:
            check.finding("error", "formal_pdf_related_identity", "正式PDF的合订稿或阅读页映射身份不符", path=item["path"])
    return {**actual, "pages": formal["pages"], "review_record": relative(report_path)}


def readme_checks(check, progress, manuscripts):
    current = progress.get("current_chapter", {})
    readme_path = BOOK / "README.md"
    text = check.bind(readme_path, "volume_readme", text=True)
    if text is not None:
        linked_line = next((line for line in text.splitlines() if current.get("file") and current["file"] in line), "")
        printed_range = re.search(r"已译[^\n]*?物理(?:第)?(\d+)\s*[—–−~～至-]\s*(\d+)页", linked_line)
        recorded = current.get("translated_full_pdf_pages")
        if printed_range and isinstance(recorded, list) and [int(printed_range[1]), int(printed_range[2])] != recorded:
            check.finding("warning", "readme_translation_range_outdated", "README中文维护稿链接旁的已译页范围与当前进度不同", readme=[int(printed_range[1]), int(printed_range[2])], progress=recorded)
        printed_notes = re.search(r"原注\s*(\d+)\s*[—–−~～至-]\s*(\d+)", linked_line)
        recorded_notes = current.get("notes_translated")
        if printed_notes and isinstance(recorded_notes, list) and [int(printed_notes[1]), int(printed_notes[2])] != recorded_notes:
            check.finding("warning", "readme_note_range_outdated", "README所记原注范围与当前进度不同", readme=[int(printed_notes[1]), int(printed_notes[2])], progress=recorded_notes)
        next_line = next((line for line in text.splitlines() if line.startswith("下一处")), "")
        readme_next = re.search(r"(?:物理|PDF)\s*(\d+)", next_line)
        progress_next = re.search(r"(?:物理|PDF)\s*(\d+)", str(current.get("next_source", "")))
        if readme_next and progress_next and readme_next[1] != progress_next[1]:
            check.finding("warning", "readme_next_position_outdated", "README的下一处接续页与当前进度不同", readme_page=int(readme_next[1]), progress_page=int(progress_next[1]))
        for target in re.findall(r"\[[^\]]*\]\((<[^>]+>|[^)]+)\)", text):
            value = target.strip("<>")
            if value.startswith(("https://", "http://", "#", "mailto:")):
                continue
            value = unquote(value.split("#", 1)[0])
            if value and not path_from(value, BOOK).exists():
                check.finding("error", "readme_broken_local_link", "本卷README本地链接目标不存在", target=value)
        if progress.get("supplement", {}).get("authorization") and ("补译" not in text or "差异" not in text):
            check.finding("warning", "readme_supplement_exception_unclear", "README未同时说明补译及版本差异，须保留范围例外")
    series = check.bind(ROOT / "README.md", "china_series_readme", text=True)
    if series and manuscripts and re.search(r"尚未(?:开始)?翻译", series):
        check.finding("warning", "series_readme_says_untranslated", "中国史README仍有尚未翻译表述；核对是否误指正在推进的第15卷")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="新报告路径；限tmp/volume15或reports/volume15，不覆盖任何已有报告")
    parser.add_argument("--strict", action="store_true", help="存在警告时也返回非零状态")
    args = parser.parse_args()
    now = datetime.now(timezone(timedelta(hours=8)))
    output = path_from(args.output) if args.output else ROOT / f"tmp/volume15/checks/structure-{now.strftime('%Y%m%d-%H%M%S-%f')}.json"
    allowed = [ROOT / "tmp/volume15", ROOT / "reports/volume15"]
    if not any(output.is_relative_to(path.resolve()) for path in allowed) or output.suffix.lower() != ".json":
        parser.error("报告仅可写入本书tmp/volume15或reports/volume15中的JSON")
    if output.exists():
        parser.error("报告目标已存在；为保护历史依据，请指定新文件名")
    check = Check()
    progress = check.json(PROGRESS, "translation_progress")
    if not isinstance(progress, dict):
        progress = {}
    sources = source_checks(check, progress)
    manuscripts = manuscript_checks(check, progress, sources)
    current = progress_checks(check, progress, manuscripts)
    stage = stage_checks(check, progress)
    formal = formal_checks(check, progress, manuscripts)
    readme_checks(check, progress, manuscripts)
    check.bind(Path(__file__), "checker_script")
    check.bind(ROOT / "scripts/volume15_io.py", "checker_helpers")
    # Check that none of the small, actively edited inputs changed after their
    # individual snapshot. Source PDFs are immutable and already hash-bound.
    for record in list(check.bound.values()):
        if record["path"].endswith((".md", "翻译进度.json")):
            actual = path_from(record["path"])
            if actual.is_file() and digest(actual) != record["sha256"]:
                check.finding("warning", "input_changed_before_check_finished", "检查结束前活动输入又有更新；当前报告保留所读快照，保存完成后重查", path=record["path"])
    counts = Counter(finding["severity"] for finding in check.findings)
    result = {
        "schema": 1, "generated_by": GENERATOR,
        "checked_at": now.isoformat(), "passed": counts["error"] == 0,
        "current_chapter": {key: progress.get("current_chapter", {}).get(key) for key in ["number", "file", "translated_full_pdf_pages", "translated_partial_pdf_page", "notes_translated", "next_source"]},
        "source_pdfs": sources, "chinese_manuscripts": manuscripts,
        "completion_categories": {"completed_same_edition_chapters": progress.get("completed_chapters", []), "completed_supplements": progress.get("completed_supplements", [])},
        "stage_pdf": stage, "formal_pdf": formal, "counts": dict(counts), "findings": check.findings,
        "bound_files": list(check.bound.values()),
        "limits": [
            "结构与身份检查不证明语义完整、准确或中文自然。",
            "页锚有序及原注对应不等于逐页正文已完整翻译。",
            "阶段PDF过期不影响继续翻译；原核验只适用于所绑定PDF和当时输入。",
            "本工具不自动更改README、进度、译文、PDF或历史校核记录。",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"结构检查：错误{counts['error']}，警告{counts['warning']}，提示{counts['info']}；中文维护稿{len(manuscripts)}份。")
    if current:
        print(f"当前章：{current['path']}；原注{current['note_definitions']}条；来源页锚{current['anchor_count']}个。")
    for finding in check.findings:
        print(f"[{finding['severity']}] {finding['code']}: {finding['message']}")
    print("报告：" + relative(output))
    return 1 if counts["error"] or (args.strict and counts["warning"]) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as error:
        print(f"结构检查失败：{error}", file=sys.stderr)
        raise SystemExit(1)
