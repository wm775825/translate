"""Read-only source audit; writes only project-local audit data and previews.

Run from cambridge_history/china. This does not initialize or replace translation.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "15 中华人民共和国下册（英文原书·缺第1章）.pdf"
DATA = ROOT / "data/volume15"
REPORTS = ROOT / "reports/volume15"
TMP = ROOT / "tmp/volume15"
VISUAL = TMP / "source-visual"
FOOTER = re.compile(r"^\s*Cambridge Histories Online\s*©\s*Cambridge University Press,\s*2008\s*$", re.M)

CHAPTERS = [
    (1, "Mao Tse-tung's thought from 1949 to 1976", "Stuart R. Schram", 1, 104),
    (2, "The Chinese state in crisis", "Harry Harding", 107, 217),
    (3, "China confronts the Soviet Union: warfare and diplomacy on China's Inner Asian frontiers", "Thomas Robinson", 218, 302),
    (4, "The succession to Mao and the end of Maoism", "Roderick MacFarquhar", 305, 401),
    (5, "The opening to America", "Jonathan D. Pollack", 402, 472),
    (6, "China's economic policy and performance", "Dwight H. Perkins", 475, 539),
    (7, "Education", "Suzanne Pepper", 540, 593),
    (8, "Creativity and politics", "Douwe Fokkema", 594, 616),
    (9, "The countryside under communism", "Richard Madsen", 619, 681),
    (10, "Urban life in the People's Republic", "Martin King Whyte", 682, 742),
    (11, "Literature under communism", "Cyril Birch", 743, 812),
    (12, "Taiwan under Nationalist rule, 1949-1982", "Ralph Clough", 815, 874),
]
PARTS = [
    ("I", "The Cultural Revolution: China in turmoil, 1966-1969", 105, 106),
    ("II", "The Cultural Revolution: the struggle for the succession, 1969-1982", 303, 304),
    ("III", "The Cultural Revolution and its aftermath", 473, 474),
    ("IV", "Life and letters under communism", 617, 618),
    ("V", "The separated province", 813, 814),
]
BACK = [
    ("Epilogue: the onus of unity", 875, 882),
    ("Appendixes: meetings and leaders", 883, 888),
    ("Bibliographical essays", 889, 938),
    ("Bibliography", 939, 1024),
]
MAPS = [
    (1, "China's physical features", 108),
    (2, "PRC: political (Wade-Giles romanization)", 154),
    (3, "PRC: political (pinyin romanization)", 156),
    (4, "The Sino-Soviet border", 258),
    (5, "Sino-Soviet clashes, March and August 1969", 259),
    (6, "China's invasion of Vietnam, 17 February - 5 March 1979", 446),
    (7, "Population", 476),
    (8, "Railways", 484),
    (9, "PRC: economic", 485),
    (10, "Treaty ports under the unequal treaties to 1911", 504),
    (11, "Coastal areas open to foreign investment, 1984", 505),
    (12, "Taiwan", 816),
]
TABLES = [
    (1, "Soviet and Chinese force levels, 1969-1976", 297),
    (2, "Soviet and Chinese force dispositions, 1969-1976", 299),
    (3, "Soviet and Chinese nuclear delivery vehicles, 1969-1976", 300),
    (4, "Politburo named after CCP's Ninth Congress, April 1969", 308),
    (5, "Lin Piao's team: allies and conspirators", 327),
    (6, "Leadership changes, April 1969-August 1973", 344),
    (7, "The political complexion of the Politburo after the death of Chou En-lai", 359),
    (8, "Indexes of industrial output during the Cultural Revolution", 481),
    (9, "Agricultural outputs and inputs during the Cultural Revolution", 481),
    (10, "Transport and commerce during the Cultural Revolution", 482),
    (11, "Realization of plan targets", 487),
    (12, "Foreign trade ratios", 490),
    (13, "Investment in capital construction by sector", 491),
    (14, "Investment-output ratios in selected industries", 492),
    (15, "The marginal capital-output ratio", 493),
    (16, "Real and nominal wages and rural collective incomes", 494),
    (17, "Economic indicators during the first phase of the readjustment period, 1979-1981", 499),
    (18, "Growth of foreign trade", 501),
    (19, "Structure of Chinese exports", 502),
    (20, "Financing China's trade deficit", 502),
    (21, "Industrial growth, 1981-1986", 507),
    (22, "Heavy and light industry: output and investment", 507),
    (23, "Growth rates of agricultural output", 517),
    (24, "Agricultural inputs", 518),
    (25, "Accounting for China's agricultural growth", 520),
    (26, "Small-scale cement plants", 523),
    (27, "Grain imports and exports", 529),
    (28, "Urban and rural consumption per capita", 534),
    (29, "Primary schools and enrollments", 578),
    (30, "Secondary schools and students: general secondary", 581),
    (31, "Secondary schools and students: specialized secondary", 582),
    (32, "High-level formal Party meetings, 1966-1982", 883),
    (33, "Party leadership, 1965-1969", 884),
    (34, "Party leadership, 1973-1982", 885),
    (35, "State leaders, 1965-1983", 887),
]


def save_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def section_record(title: str, start: int, end: int, pages: list[str]) -> dict:
    physical = [start - 78, end - 78]
    return {
        "title": title,
        "printed_pages": [start, end],
        "pdf_pages": physical,
        "boundary_text": {
            "first": pages[physical[0] - 1][:1000],
            "last": pages[physical[1] - 1][-1000:],
        },
        "range_basis": "Directory start; end precedes next chapter/part/section, not a claim that all terminal pages contain prose.",
    }


def header_candidates(line: str) -> list[int]:
    parts = re.split(r"\s{2,}", line.strip())
    result = []
    for item in (parts[:1] + parts[-1:]):
        candidate = re.sub(r"\s", "", item).translate(str.maketrans("IOoil", "10011"))
        if re.fullmatch(r"\d{1,4}", candidate):
            result.append(int(candidate))
    return sorted(set(result))


def roman(number: int) -> str:
    result = ""
    for value, symbol in [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]:
        while number >= value:
            result += symbol
            number -= value
    return result


def main() -> None:
    for path in (DATA, REPORTS, TMP, VISUAL):
        path.mkdir(parents=True, exist_ok=True)
    extractor = shutil.which("pdftotext")
    if not extractor:
        raise SystemExit("pdftotext not found")
    raw_path = TMP / "audit-source-layout.txt"
    subprocess.run([extractor, "-layout", "-enc", "UTF-8", str(SOURCE), str(raw_path)], check=True)
    raw_pages = raw_path.read_text(encoding="utf-8").split("\f")
    if not raw_pages[-1].strip():
        raw_pages.pop()
    reader = PdfReader(SOURCE)
    assert len(raw_pages) == len(reader.pages) == 946
    pages = [FOOTER.sub("", page).strip() for page in raw_pages]
    page_map = []
    for i, (page, text) in enumerate(zip(reader.pages, pages), start=1):
        first = next(iter(text.splitlines()), "")
        candidates = header_candidates(first)
        expected = roman(i) if i <= 26 else str(i + 78)
        nominal = i if i <= 26 else i + 78
        record = {
            "pdf_page": i,
            "nominal_printed_page": expected,
            "nominal_printed_ordinal": nominal,
            "page_number_system": "roman front matter (same ordinal)" if i <= 26 else "arabic",
            "header_text": first,
            "header_numeric_candidates": candidates,
            "expected_header_number_automatically_matched": nominal in candidates,
            "text_empty_after_footer_removal": not text,
            "text_chars_after_footer_removal": len(text),
            "page_size_pt": [float(page.mediabox.width), float(page.mediabox.height)],
            "mapping_basis": "Front-matter ordinal; no visible number on some title/blank pages" if i <= 26 else "Section-wide +78 mapping corroborated by numeric headers; absent headers remain inferred",
        }
        if i in (30, 31):
            record["mapping_exception"] = "Physical30 blank; physical31 complete landscape Map1, listed as original108; map image has no visible Arabic page number. Treat physical30-31 as original108-109 range."
        if i in (76, 77):
            record["mapping_exception"] = "Physical76 blank; physical77 complete landscape Map2. Directory and insertion position correspond to original154-155, but embedded map image itself visibly carries52-53. Preserve both; do not use image numbers to renumber surrounding prose."
        if i in (78, 79):
            record["mapping_exception"] = "Physical78 blank; physical79 complete landscape Map3. Directory and insertion position correspond to original156-157, but embedded map image itself visibly carries54-55. Preserve both; do not use image numbers to renumber surrounding prose."
        page_map.append(record)
    save_json(DATA / "page-map.json", {
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "warning": "Nominal label != directly observed printed page. OCR header matching supports sequence, not text or semantic completeness.",
        "segments": [
            {"pdf_pages": [1, 26], "printed_ordinal_range": [1, 26], "system": "roman", "qualification": "Title/copyright/blank pages may be unnumbered."},
            {"absent_pdf_pages": True, "printed_pages": [1, 104], "content": "Chapter1"},
            {"pdf_pages": [27, 946], "printed_pages": [105, 1024], "offset": 78, "qualification": "Mapped by corroborated section sequence, with unnumbered blanks/part leaves/map plates as noted per page."},
            {"absent_pdf_pages": True, "printed_start": 1025, "printed_end": None, "content": "Glossary-index; final extent unknown from this PDF"},
        ],
        "pages": page_map,
    })
    chapters = []
    for number, title, author, start, end in CHAPTERS:
        if number == 1:
            chapters.append({"chapter": number, "title": title, "author": author, "printed_pages": [start, end], "pdf_pages": None, "status": "missing"})
        else:
            item = section_record(title, start, end, pages)
            item.update(chapter=number, author=author, status="present, not semantically audited")
            chapters.append(item)
    maps = [{"number": n, "title": title, "directory_printed_page": p, "nominal_pdf_page": p - 78, "presence_status": "directory listed; individual image verification pending"} for n, title, p in MAPS]
    maps[0].update(actual_pdf_page=31, presence_status="visually verified complete landscape original image; physical30 blank")
    maps[1].update(actual_pdf_page=77, directory_position_range=[154, 155], image_printed_numbers=[52, 53], presence_status="visually verified complete landscape image; physical76 blank; bitmap carries52-53 while directory/insertion position is154-155")
    maps[2].update(actual_pdf_page=79, directory_position_range=[156, 157], image_printed_numbers=[54, 55], presence_status="visually verified complete landscape image; physical78 blank; bitmap carries54-55 while directory/insertion position is156-157")
    tables = [{"number": n, "title": title, "directory_printed_page": p, "nominal_pdf_page": p - 78, "presence_status": "directory listed; individual values/layout verification pending"} for n, title, p in TABLES]
    audit = {
        "date": "2026-11-08",
        "source": {
            "path": SOURCE.name,
            "bytes": SOURCE.stat().st_size,
            "sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "pdf_pages": len(reader.pages),
            "book_title": "The Cambridge History of China, Volume15, The People's Republic, Part2: Revolutions within the Chinese Revolution, 1966-1982",
            "volume_editors": ["Roderick MacFarquhar", "John K. Fairbank"],
            "general_editors": ["Denis Twitchett", "John K. Fairbank"],
            "paper_first_published": 1991,
            "online_footer_year": 2008,
            "identity_evidence_pdf_pages": [1, 3, 4],
            "metadata": {str(k): str(v) for k, v in (reader.metadata or {}).items()},
            "bookmarks": len(reader.outline),
            "page_labels_in_pdf": bool(reader.trailer["/Root"].get("/PageLabels")),
        },
        "front_matter": [
            {"title": "Half-title/title/copyright", "pdf_pages": [1, 4]},
            {"title": "General editors' preface", "pdf_pages": [5, 6], "printed_pages": ["v", "vi"]},
            {"title": "Contents", "pdf_pages": [7, 11], "printed_pages": ["vii", "xi"]},
            {"title": "List of maps", "pdf_pages": [12, 12], "printed_pages": ["xii", "xii"]},
            {"title": "List of tables", "pdf_pages": [13, 14], "printed_pages": ["xiii", "xiv"]},
            {"title": "Pinyin/Wade-Giles conversion tables", "pdf_pages": [15, 19], "printed_pages": ["xv", "xix"]},
            {"title": "Blank", "pdf_pages": [20, 20]},
            {"title": "Preface to volume15", "pdf_pages": [21, 23], "printed_pages": ["xxi", "xxiii"]},
            {"title": "Acronyms", "pdf_pages": [24, 25], "printed_pages": ["xxiv", "xxv"]},
            {"title": "Blank", "pdf_pages": [26, 26]},
        ],
        "chapters": chapters,
        "part_leaves": [section_record(title, start, end, pages) | {"part": part} for part, title, start, end in PARTS],
        "back_matter": [section_record(title, start, end, pages) for title, start, end in BACK],
        "maps": maps,
        "tables": tables,
        "missing": [
            {"content": "Chapter1", "printed_pages": [1, 104], "evidence": "Directory includes chapter1 on p1; physical26 blank is followed by PartI leaf105 and chapter2 at107. No chapter1 text exists among the 946 extracted pages.", "supplement": "../第15卷补充来源.json", "supplement_is_not_same_edition_restoration": True},
            {"content": "Glossary-index", "printed_start": 1025, "printed_end": None, "evidence": "Contents lists Glossary-index1025; final physical946 is Bibliography1024, not index."},
        ],
        "automatic_checks": {
            "all_physical_pages_extracted": len(pages),
            "arabic_pages_with_matching_ocr_header": sum(p["expected_header_number_automatically_matched"] for p in page_map[26:]),
            "arabic_pages_total": 920,
            "empty_text_candidates": [p["pdf_page"] for p in page_map if p["text_empty_after_footer_removal"]],
            "nonstandard_width_pages": [p["pdf_page"] for p in page_map if p["page_size_pt"][0] > 500],
            "replacement_character_pages": [i + 1 for i, text in enumerate(pages) if "\ufffd" in text],
        },
        "limits": [
            "All 946 physical pages were mechanically extracted and headers examined; this is not full semantic or paragraph/footnote completeness review.",
            "Chapter/section starts and directory were read in extracted text; generated boundary contact sheets require actual visual inspection separately recorded in report.",
            "Map/table lists are directory inventories, not evidence that all map labels/table cells have been verified.",
            "No original PDF was edited, no missing text synthesized, and the Schram supplement was not merged.",
        ],
    }
    save_json(DATA / "source-audit.json", audit)
    # Inspectable boundary contacts from original rendered pages, not OCR text.
    boundary_pages = sorted(set([1, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14, 20, 24, 25, 26, 27, 28, 29, 30, 31, 32, 946] + [p - 78 for row in CHAPTERS[1:] for p in (row[3], row[4])] + [p - 78 for row in BACK for p in (row[1], row[2])]))
    renderer = shutil.which("pdftoppm")
    if not renderer:
        raise SystemExit("pdftoppm not found")
    for physical in boundary_pages:
        output = VISUAL / f"p{physical}.png"
        if not output.exists():
            subprocess.run([renderer, "-f", str(physical), "-singlefile", "-r", "75", "-png", str(SOURCE), str(output.with_suffix(""))], check=True, stdout=subprocess.DEVNULL)
    contact_paths = []
    for group_no, start in enumerate(range(0, len(boundary_pages), 16), start=1):
        group = boundary_pages[start:start + 16]
        sheet = Image.new("RGB", (1440, 2160), "#e6e6e6")
        draw = ImageDraw.Draw(sheet)
        for j, physical in enumerate(group):
            with Image.open(VISUAL / f"p{physical}.png") as page:
                page.thumbnail((340, 500))
                x, y = (j % 4) * 360, (j // 4) * 540
                sheet.paste(page, (x + (360 - page.width) // 2, y + 25))
                label = f"PDF {physical} / nominal {physical + 78 if physical > 26 else 'front ' + str(physical)}"
                draw.text((x + 8, y + 6), label, fill="black")
        destination = VISUAL / f"audit-contact-{group_no}.jpg"
        sheet.save(destination, quality=92)
        contact_paths.append(destination.relative_to(ROOT).as_posix())
    report_path = REPORTS / "原书结构审计.json"
    prior = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    if prior.get("source_sha256") != audit["source"]["sha256"]:
        prior = {}
    save_json(report_path, {
        "date": "2026-11-08",
        "source_sha256": audit["source"]["sha256"],
        "source_path": audit["source"]["path"],
        "audit_data": "../../data/volume15/source-audit.json",
        "page_mapping": "../../data/volume15/page-map.json",
        "text_read_pdf_pages": [1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 27, 29, 32] + boundary_pages,
        "generated_png_pdf_pages": boundary_pages,
        "generated_contact_sheets": contact_paths,
        "generated_extra_png_pdf_pages": prior.get("generated_extra_png_pdf_pages", []),
        "actually_viewed_png_pdf_pages": prior.get("actually_viewed_png_pdf_pages", []),
        "actually_viewed_contact_sheets": prior.get("actually_viewed_contact_sheets", []),
        "visual_findings": prior.get("visual_findings", []),
        "automatic_checks": audit["automatic_checks"],
        "conclusion": "Structure catalogued; chapter1 and glossary-index missing; paragraph/footnote semantic and table/map content checks remain necessary during translation.",
    })
    print(json.dumps({"source_sha256": audit["source"]["sha256"], "checks": audit["automatic_checks"], "contacts": contact_paths, "boundary_pages": boundary_pages}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
