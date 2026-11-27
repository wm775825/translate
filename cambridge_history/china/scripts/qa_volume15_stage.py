"""Check a current stage PDF against its own build manifest and input hashes.

This is an automatic structural/layout check; it does not prove translation
accuracy or replace visual review. All reports remain in china/tmp/volume15.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pdfplumber
from pypdf import PdfReader
from pypdf.generic import IndirectObject

ROOT = Path(__file__).resolve().parents[1]
STAGE_ROOT = ROOT / "tmp/volume15"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_path(value):
    path = Path(value)
    return (path if path.is_absolute() else ROOT / path).resolve()


def normalized(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text))


def markdown_visible_units(text):
    """Independent probes from source Markdown, not renderer's text-unit list.

    Only display syntax is removed. Source paragraphs, quote lines, continued
    footnote paragraphs, captions and individual table cells remain checkable.
    The reader displays note IDs by their final numeric component.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?m)(?<!\n)\n(?=\[\^[^\]\n]+\]:)", "\n\n", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r'<a\s+id="[^"]+"\s*></a>', "", text)

    def inline_visible(value):
        value = re.sub(r"\[\^([^\]]+)\]", lambda m: m[1].rsplit("-", 1)[-1], value)
        value = re.sub(r"!?\[([^\]]+)\]\((?:<[^>]+>|[^)]+)\)", r"\1", value)
        value = re.sub(r"\*\*([^\n]+?)\*\*", r"\1", value)
        value = re.sub(r"\*([^\n*]+?)\*", r"\1", value)
        return re.sub(r"`([^`]+)`", r"\1", value)

    probes = []
    for raw in re.split(r"\n[ \t]*\n", text):
        block = raw.strip()
        if not block:
            continue
        block = re.sub(r"(?m)^#{1,4}\s+", "", block)
        block = re.sub(r"(?m)^> ?", "", block)
        note = re.match(r"^\[\^([^\]]+)\]:\s*", block)
        if note:
            block = note[1].rsplit("-", 1)[-1] + ". " + block[note.end():]
        if block.startswith("|"):
            for line in block.splitlines():
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells):
                    continue
                probes.extend(inline_visible(cell) for cell in cells if cell)
        else:
            probes.append(inline_visible(block))
    return probes


def check(args):
    manifest_path = task_path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pdf_path = task_path(manifest["pdf"])
    if not pdf_path.is_relative_to(STAGE_ROOT.resolve()):
        raise ValueError("此工具仅检查本书 tmp/volume15 内的阶段PDF")
    output = task_path(args.output) if args.output else manifest_path.with_name(manifest_path.name.replace(".build.json", ".qa.json"))
    if output == manifest_path or not output.is_relative_to(STAGE_ROOT.resolve()):
        raise ValueError("QA报告须另存本书 tmp/volume15 内，不能覆盖构建清单")
    issues = []

    def issue(kind, **details):
        issues.append({"kind": kind, **details})

    actual_hash = digest(pdf_path)
    if actual_hash != manifest["sha256"]:
        issue("pdf_hash_changed", expected=manifest["sha256"], actual=actual_hash)
    if not manifest.get("stage_only"):
        issue("not_a_stage_manifest")
    if manifest.get("whole_available_volume"):
        collection = manifest.get("collection", {})
        collection_path = task_path(collection["path"]) if "path" in collection else None
        if not collection_path or not collection_path.is_file() or digest(collection_path) != collection.get("sha256"):
            issue("collection_identity_changed")
        if len(manifest["inputs"]) != 22:
            issue("edition_input_count", actual=len(manifest["inputs"]))
        main_pages = sorted(int(k[4:]) for k in manifest["source_anchors"] if re.fullmatch(r"pdf-\d+", k))
        supplement_pages = sorted(int(k[11:]) for k in manifest["source_anchors"] if re.fullmatch(r"schram-pdf-\d+", k))
        if main_pages != list(range(1, 947)) or supplement_pages != list(range(105, 204)):
            issue("edition_page_coverage", main_count=len(main_pages), supplement_count=len(supplement_pages))
    for item in manifest["inputs"]:
        path = task_path(item["path"])
        if not path.is_file():
            issue("missing_input", path=item["path"])
        elif digest(path) != item["sha256"]:
            issue("input_changed_after_build", path=item["path"])
    for item in manifest.get("images", []):
        path = task_path(item["path"])
        if not path.is_file() or digest(path) != item["sha256"]:
            issue("image_missing_or_changed", path=item["path"])
    if manifest.get("missing_glyphs"):
        issue("missing_glyphs", glyphs=manifest["missing_glyphs"])
    reader = PdfReader(pdf_path)
    if len(reader.pages) != manifest["pages"]:
        issue("page_count_changed", expected=manifest["pages"], actual=len(reader.pages))
    destinations = reader.named_destinations
    page_objects = {page.indirect_reference.idnum: i for i, page in enumerate(reader.pages)}

    def target_page(destination):
        if isinstance(destination, str):
            key = destination.lstrip("/")
            if key not in destinations:
                return None
            return reader.get_destination_page_number(destinations[key])
        if isinstance(destination, IndirectObject):
            destination = destination.get_object()
        if isinstance(destination, (list, tuple)) and destination:
            page = destination[0]
            if isinstance(page, IndirectObject):
                return page_objects.get(page.idnum)
            ref = getattr(page, "indirect_reference", None)
            if ref:
                return page_objects.get(ref.idnum)
        if isinstance(destination, dict) and "/D" in destination:
            return target_page(destination["/D"])
        return None

    expected = set(manifest["source_anchors"])
    for nid, count in manifest["note_references"].items():
        expected.update(f"ref-{nid}-{i}" for i in range(1, count + 1))
    expected.update("note-" + nid for nid in manifest["note_definitions"])
    expected.update(heading["key"] for heading in manifest["headings"])
    missing_destinations = sorted(expected - set(destinations))
    if missing_destinations:
        issue("missing_named_destinations", names=missing_destinations)
    for key in sorted(expected & set(destinations)):
        page_number = reader.get_destination_page_number(destinations[key])
        if page_number is None or not 0 <= page_number < len(reader.pages):
            issue("invalid_named_destination", name=key, page=page_number)
    refs = manifest["note_references"]
    defs = manifest["note_definitions"]
    if set(refs) != set(defs) or any(count != 1 for count in defs.values()):
        issue("note_structure", references=refs, definitions=defs)

    link_count, internal_links, external_links, font_resources = 0, 0, 0, {}
    for page_index, page in enumerate(reader.pages):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        for indirect in page.get("/Annots", []):
            annotation = indirect.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            link_count += 1
            rect = list(map(float, annotation["/Rect"]))
            if rect[0] > rect[2] or rect[1] > rect[3] or rect[0] < -.5 or rect[1] < -.5 or rect[2] > width + .5 or rect[3] > height + .5:
                issue("invalid_link_rectangle", page=page_index + 1, rectangle=rect)
            action = annotation.get("/A", {})
            if hasattr(action, "get_object"):
                action = action.get_object()
            if action.get("/S") == "/URI":
                external_links += 1
                continue
            destination = annotation.get("/Dest", action.get("/D"))
            if destination is None or target_page(destination) is None:
                issue("unresolved_internal_link", page=page_index + 1, destination=str(destination))
            else:
                internal_links += 1
        resources = page.get("/Resources", {})
        if hasattr(resources, "get_object"):
            resources = resources.get_object()
        fonts = resources.get("/Font", {})
        if hasattr(fonts, "get_object"):
            fonts = fonts.get_object()
        for name, font in fonts.items():
            font = font.get_object()
            base_font = str(font.get("/BaseFont", name))
            if base_font in font_resources:
                continue
            descriptor = font.get("/FontDescriptor")
            if descriptor:
                descriptor = descriptor.get_object()
            embedded = bool(descriptor and any(key in descriptor for key in ["/FontFile", "/FontFile2", "/FontFile3"]))
            font_resources[base_font] = {"embedded": embedded, "to_unicode": "/ToUnicode" in font, "subtype": str(font.get("/Subtype"))}

    body_rect = manifest["body_rect_points"]
    text_pages, empty_pages, char_boundary, body_boundary = [], [], [], []
    with pdfplumber.open(pdf_path) as document:
        for page_index, page in enumerate(document.pages):
            # Remove the known running furniture before joining across page breaks.
            cropped = page.crop(tuple(body_rect))
            page_text = cropped.extract_text(x_tolerance=1.5, y_tolerance=3) or ""
            text_pages.append(page_text)
            if not (page.extract_text() or "").strip():
                empty_pages.append(page_index + 1)
            for char in page.chars:
                if not char.get("text", "").strip():
                    continue
                x0, x1 = float(char["x0"]), float(char["x1"])
                top, bottom = float(char["top"]), float(char["bottom"])
                if x0 < -.5 or x1 > page.width + .5 or top < -.5 or bottom > page.height + .5:
                    char_boundary.append({"page": page_index + 1, "text": char["text"], "bbox": [x0, top, x1, bottom]})
                if body_rect[1] - 3 <= top <= body_rect[3] + 3:
                    if x0 < body_rect[0] - 1 or x1 > body_rect[2] + 1 or bottom > body_rect[3] + 3:
                        body_boundary.append({"page": page_index + 1, "text": char["text"], "bbox": [x0, top, x1, bottom]})
    if char_boundary:
        issue("characters_outside_page", count=len(char_boundary), examples=char_boundary[:30])
    if body_boundary:
        issue("characters_outside_body", count=len(body_boundary), examples=body_boundary[:30])
    if empty_pages:
        issue("unexpected_empty_pages", pages=empty_pages)
    joined = normalized("".join(text_pages))
    # Geometric line extraction interleaves wrapped cells in a table header.
    # For source table cells only, also check the PDF content-stream order,
    # which retains each ReportLab cell's consecutive text. Prose continues
    # to require the cropped geometric reading-order extraction above.
    table_probes = set()
    for item in manifest["inputs"]:
        path = task_path(item["path"])
        if path.is_file():
            for block in re.split(r"\n[ \t]*\n", path.read_text(encoding="utf-8")):
                if block.lstrip().startswith("|"):
                    table_probes.update(normalized(unit) for unit in markdown_visible_units(block))
    content_order = normalized("".join(page.extract_text() or "" for page in reader.pages))
    table_cell_fallbacks = set()

    def covered(probe):
        if probe in joined:
            return True
        if probe in table_probes and probe in content_order:
            table_cell_fallbacks.add(probe)
            return True
        return False

    missing_units = []
    for i, unit in enumerate(manifest["text_units"]):
        probe = normalized(unit)
        if probe and not covered(probe):
            missing_units.append({"unit": i, "text": unit})
    if missing_units:
        issue("text_units_not_found", count=len(missing_units), units=missing_units)
    source_units_checked, source_units_missing = 0, []
    for item in manifest["inputs"]:
        path = task_path(item["path"])
        if not path.is_file():
            continue
        for i, unit in enumerate(markdown_visible_units(path.read_text(encoding="utf-8"))):
            source_units_checked += 1
            probe = normalized(unit)
            if probe and not covered(probe):
                source_units_missing.append({"input": item["path"], "unit": i, "text": unit})
    if source_units_missing:
        issue("source_markdown_text_not_found", count=len(source_units_missing), units=source_units_missing)
    if "\ufffd" in joined:
        issue("replacement_character_in_pdf_text")
    pdf_metadata = {"title": reader.metadata.title, "author": reader.metadata.author}
    expected_label = "中文校订版" if manifest.get("whole_available_volume") else "阶段译稿"
    if expected_label not in (reader.metadata.title or ""):
        issue("edition_label_missing_in_metadata", expected=expected_label)
    result = {
        "schema": 1, "pdf": manifest["pdf"], "sha256": actual_hash,
        "bytes": pdf_path.stat().st_size, "pages": len(reader.pages),
        "manifest": manifest_path.relative_to(ROOT).as_posix(), "manifest_sha256": digest(manifest_path),
        "scope": manifest["scope"], "passed": not issues, "issues": issues,
        "text_units_checked": len(manifest["text_units"]), "text_units_not_found": len(missing_units),
        "source_markdown_units_checked": source_units_checked,
        "source_markdown_units_not_found": len(source_units_missing),
        "wrapped_table_cells_verified_in_content_order": sorted(table_cell_fallbacks),
        "text_coverage_method": "Cropped geometric extraction; source table cells may additionally match consecutive content-stream text when wrapped headers interleave geometrically.",
        "source_anchors": len(manifest["source_anchors"]), "named_destinations": len(destinations),
        "notes": len(defs), "note_references": sum(refs.values()),
        "links": {"total": link_count, "internal": internal_links, "external": external_links},
        "font_resources": font_resources, "metadata": pdf_metadata,
        "visual_review_completed": False,
        "limitations": "结构、文本进入PDF和几何边界检查，不证明语义准确、完整翻译或视觉排版已通过；须另记实际看页范围。",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: result[key] for key in ["pdf", "sha256", "pages", "passed", "text_units_not_found", "links", "issues"]}, ensure_ascii=False, indent=2))
    print("QA报告：" + output.relative_to(ROOT).as_posix())
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="相对本书目录的构建清单")
    parser.add_argument("--output", help="默认同目录 .qa.json")
    raise SystemExit(check(parser.parse_args()))
