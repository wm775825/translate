"""核验当前序章 PDF 与两份分章维护稿，结果写入本卷 tmp。"""
from pathlib import Path
from xml.etree import ElementTree
import csv
import hashlib
import json
import re
import subprocess

from pypdf import PdfReader
from reportlab.pdfbase.ttfonts import TTFontFile
from io import BytesIO

BASE = Path(__file__).resolve().parents[1]
ARTIFACT = BASE / "tmp/21-序章-中文试读.pdf"


def compact(text):
    return "".join(text.split())


def read_md(directory):
    text = (BASE / directory / "00_序章.md").read_text(encoding="utf-8")
    anchors = re.findall(r'<a id="pdf-(\d+)"></a><!-- PDF page (\d+); original page (\d+) -->', text)
    assert anchors == [(str(n), str(n), str(n - 12)) for n in range(19, 34)], directory
    assets = re.findall(r'!\[.*?\]\((.*?)\)', text)
    assert len(assets) == 3 and all((BASE / directory / p).is_file() for p in assets)
    assert "�" not in text and "(cid:" not in text
    return re.sub(r'<a id="pdf-\d+"></a><!--.*?-->', "", text)


def markdown_text(text):
    parts = []
    for line in text.splitlines():
        if line.startswith("![") or line.startswith("|---"):
            continue
        line = line.lstrip("#> ").replace("**", "")
        if line.startswith("|"):
            line = "".join(line.strip("|").split("|"))
        parts.append(compact(line))
    return "".join(parts)


def numeric_rows(text):
    result = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [v.strip().replace(",", "") for v in line.strip("|").split("|")]
        if cells[1].isdigit():
            result.append(cells[1:])
    return result


def check_reader():
    japanese = read_md("日文底稿")
    chinese = read_md("中文译稿")
    table = numeric_rows(japanese)
    assert table == numeric_rows(chinese) and len(table) == 6 and all(len(row) == 6 for row in table)
    with (BASE / "data/逐页定位.tsv").open(encoding="utf-8", newline="") as handle:
        mapping = list(csv.DictReader(handle, delimiter="\t"))
    assert [int(row["扫描物理页"]) for row in mapping] == list(range(1, 418))
    assert [int(row["原书页"]) for row in mapping[397:404]] == list(range(396, 389, -1))

    reader = PdfReader(ARTIFACT)
    extracted = []
    images = []
    used_fonts = set()
    for n, page in enumerate(reader.pages, 1):
        lines = [x.strip() for x in page.extract_text().splitlines() if x.strip()]
        assert lines[0].startswith("讲谈社《日本的历史》") and lines[1] == "明治人的才干"
        assert lines[2].startswith("佐佐木隆") and lines[3] == str(n)
        extracted.extend(lines[4:])
        images.extend([n] * len(page.images))
        for entry in page["/Resources"]["/Font"].get_object().values():
            font = entry.get_object()
            if font.get("/Subtype") == "/TrueType":
                descriptor = font["/FontDescriptor"]
                assert font.get("/ToUnicode") and descriptor.get("/FontFile2")
                used_fonts.add(str(font["/BaseFont"]).split("+")[-1])
                # 同一字形可有多个子集，逐个验证已嵌入的字体数据可读。
                TTFontFile(BytesIO(descriptor["/FontFile2"].get_data()))
    assert len(images) == 3
    assert compact("".join(extracted)) == markdown_text(chinese), "PDF 文字与维护稿不一致"
    outline = [reader.outline[0], *reader.outline[1]]
    assert all(reader.get_destination_page_number(entry) in range(len(reader.pages)) for entry in outline)
    headings = [compact(v.lstrip("# ")) for v in chinese.splitlines() if v.startswith("#")]
    assert [compact(e.title) for e in outline if e.title != "主要国家的国力"] == headings
    bounds = subprocess.run(["pdftotext", "-bbox", str(ARTIFACT), "-"],
                            check=True, capture_output=True).stdout
    pages = ElementTree.fromstring(bounds).findall(".//{*}page")
    assert len(pages) == len(reader.pages)
    for page in pages:
        w, h = float(page.get("width")), float(page.get("height"))
        for word in page.findall("{*}word"):
            x, y, right, bottom = [float(word.get(k)) for k in ("xMin", "yMin", "xMax", "yMax")]
            assert 0 <= x < right <= w and 0 <= y < bottom <= h, word.text
    return {"file": ARTIFACT.relative_to(BASE).as_posix(), "sha256": hashlib.sha256(ARTIFACT.read_bytes()).hexdigest(),
            "bytes": ARTIFACT.stat().st_size, "pages": len(reader.pages), "bookmarks": len(outline),
            "headings": len(headings)-1, "image_pages": images, "table_numeric_cells": 36,
            "matched_characters_after_removing_whitespace_and_markdown": len(markdown_text(chinese)),
            "embedded_truetype_fonts": sorted(used_fonts), "text_within_page": True,
            "matched_anchors_per_language": 15, "page_mapping_rows": len(mapping)}


if __name__ == "__main__":
    result = check_reader()
    dest = BASE / "tmp/试读核验/自动核验.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(dest.read_text(encoding="utf-8"))
