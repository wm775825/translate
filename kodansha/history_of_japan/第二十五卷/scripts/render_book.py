"""用 Poppler 渲染全部中文阅读版页，并按排版定位生成放大校样。"""
import hashlib
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader

from build_book import STAGE, VOLUME, NAME

book = STAGE / (NAME+".pdf")
manifest = json.loads((STAGE/"定位.json").read_text(encoding="utf8"))
digest = hashlib.sha256(book.read_bytes()).hexdigest()
assert digest == manifest["sha256"]
dest = VOLUME / "tmp/整书看页" / digest[:12]
dest.mkdir(exist_ok=True, parents=True)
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
special = {1,2,count}
for key,(n,y) in manifest["positions"].items():
    if key.startswith("part-") or key in {f"pdf-{i}" for i in (5,8,23,43,95,125,130,173,207,210,217,218,220,245,277,305,347,368,378,384,386,391,396,397,400,403,405)}:
        special.add(n)
special.add(manifest["positions"]["pdf-7"][0])
special.add(manifest["positions"]["pdf-217"][0]+1)
special.add(manifest["positions"]["pdf-403"][0]+1)
special.update(manifest["positions"]["pdf-384"][0] + i for i in (1,2))
for n in sorted(special):
    subprocess.run(["pdftoppm","-f",str(n),"-l",str(n),"-singlefile","-scale-to","1000","-png",
                    str(book),str(dest/f"detail-{n:03}")],check=True)
print("全页",count,"重点页",sorted(special))
(dest/"渲染清单.json").write_text(json.dumps({"SHA256":digest,"页数":count,
    "联系表":[f"sheet-{n:03}.jpg" for n in range(1,count+1,40)],
    "放大页":sorted(special)},ensure_ascii=False,indent=2),encoding="utf8")
