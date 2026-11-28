"""用 Poppler 渲染全部中文阅读版页，并按排版定位生成放大校样。"""
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader

from build_book import STAGE, VOLUME, NAME

dest = VOLUME / "tmp/整书看页"
dest.mkdir(exist_ok=True, parents=True)
book = STAGE / (NAME+".pdf")
manifest = json.loads((STAGE/"定位.json").read_text(encoding="utf8"))
count = len(PdfReader(book).pages)
subprocess.run(["pdftoppm","-scale-to","210","-png",str(book),str(dest/"thumb")],check=True)
digits = len(str(count))
thumbs = [dest/f"thumb-{n:0{digits}d}.png" for n in range(1,count+1)]
assert all(path.is_file() for path in thumbs)
for start in range(0,count,40):
    sheet = Image.new("RGB",(8*156,5*229),"#dad8d4")
    draw = ImageDraw.Draw(sheet)
    for n,path in enumerate(thumbs[start:start+40]):
        with Image.open(path) as pg:
            x,y = n%8*156+3,n//8*229+2
            sheet.paste(pg,(x,y))
            draw.text((x+4,y+211),str(start+n+1),fill="black")
    sheet.save(dest/f"sheet-{start+1:03}.jpg",quality=88)
special = {1,2,4,17,33,61,113,180,238,count}
for key,(n,y) in manifest["positions"].items():
    if key.startswith("part-") or key in {f"pdf-{i}" for i in (5,26,37,79,95,135,160,200,243,306,350,386,388,396,403,410,415,418,419)}:
        special.add(n)
for n in sorted(special):
    subprocess.run(["pdftoppm","-f",str(n),"-l",str(n),"-singlefile","-scale-to","1000","-png",
                    str(book),str(dest/f"detail-{n:03}")],check=True)
print("全页",count,"重点页",sorted(special))
