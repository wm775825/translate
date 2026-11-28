"""按扫描物理页读取识读档。正文按竖排栏序，横排另列。"""
import argparse
import re
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/逐页识读.zip"


def read_page(archive, number):
    page = ElementTree.fromstring(archive.read(f"p{number:03}.xml")).find("PAGE")
    width = int(page.attrib["WIDTH"])
    height = int(page.attrib["HEIGHT"])
    vertical, horizontal = [], []
    for line in page.iter("LINE"):
        x, y, w, h = (int(line.attrib[k]) for k in ("X", "Y", "WIDTH", "HEIGHT"))
        value = line.get("STRING", "").strip()
        if not value or (y > height * .90 and len(value) < 5 and re.fullmatch(r"[0-9oO〇一二三四五六七八九十 ]+", value)):
            continue
        if h < w:
            horizontal.append((y, x, value))
        elif (x < width * .13 or x > width * .88) and re.match(r"^[―—ー一\s]*(第.{1,3}章|序章|終章)", value):
            continue
        else:
            vertical.append((-x, y, y + h, value))
    vertical.sort()
    lines = []
    previous_top = previous_bottom = None
    for _, top, bottom, value in vertical:
        if previous_bottom is not None and (previous_bottom < height * .856 or 24 < top - previous_top < 95):
            lines.append("\n")
        lines.append(value)
        previous_top, previous_bottom = top, bottom
    return "".join(lines).strip(), "".join(value for _, _, value in sorted(horizontal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int, nargs="?")
    args = parser.parse_args()
    with ZipFile(ARCHIVE) as archive:
        for n in range(args.first, (args.last or args.first) + 1):
            body, caption = read_page(archive, n)
            print(f"【{n}】\n{body}")
            if caption:
                print(f"〔横組〕{caption}")
