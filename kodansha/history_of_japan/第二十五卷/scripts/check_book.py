"""校核实际 PDF 的文字、原图、索引目标、字体、页边界与书签。可对正式成品重跑。"""
import argparse
from io import BytesIO
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from itertools import groupby
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

from build_book import ANCHOR, FILES, H, LINK, NAME, PICTURE, STAGE, VOLUME, W, blocks, table_rows


def norm(value):
    return re.sub(r'\s+',"",value)


def material(path):
    pieces, images = [], []
    for block in blocks(path):
        figure = PICTURE.fullmatch(block)
        if figure:
            images.append(path.parent / figure[2])
            if not re.fullmatch(r"原图 *[0-9]+", figure[1]):
                pieces.append(figure[1])
            continue
        block = ANCHOR.sub("",block)
        block = LINK.sub(lambda m:m[1],block).replace("*","")
        if block.startswith("|"):
            pieces.extend(cell for row in table_rows(block) for cell in row)
        else:
            pieces.append(re.sub(r'^(?:#{1,3} |> ?)', '',block,flags=re.M))
    return norm("".join(pieces)),images


def flatten(items):
    for item in items:
        if isinstance(item,list):
            yield from flatten(item)
        else:
            yield item


def check(pdf, report):
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    manifest = (VOLUME/"data/中文PDF定位.json" if pdf.parent == VOLUME/"output/pdf" else STAGE/"定位.json")
    source = json.loads(manifest.read_text(encoding="utf8"))
    positions = source["positions"]
    assert digest == source["sha256"], "待核PDF与定位清单不符"
    doc = PdfReader(pdf)
    page_ids = {p.indirect_reference.idnum:n for n,p in enumerate(doc.pages,1)}
    heads = list(flatten(doc.outline))
    errors, image_content, link_pages = [], [], {}
    image_boxes = 0
    embedded_fonts = set()
    actual_text = {}
    for n,page in enumerate(doc.pages,1):
        def image_bounds(op, args, cm, tm):
            nonlocal image_boxes
            if op != b"Do":
                return
            a,b,c,d,e,f = cm
            corners = [(a*x+c*y+e,b*x+d*y+f) for x,y in ((0,0),(1,0),(0,1),(1,1))]
            if any(x < 8 or y < 8 or x > W-8 or y > H-8 for x,y in corners):
                errors.append(f"第{n}页图像越界")
            image_boxes += 1
        raw = page.extract_text(visitor_operand_before=image_bounds) or ""
        if n >= 3:
            expected_start = f"讲谈社《日本的历史》　第二十五卷\n日本何去何从\n{n}\n"
            if not raw.startswith(expected_start):
                errors.append(f"第{n}页页眉／页脚不符")
            cleaned = raw.removeprefix(expected_start)
            actual_text[n] = norm(cleaned)
            if not actual_text[n] and not re.search(rb"/[^ /]+\s+Do\b",page.get_contents().get_data()):
                errors.append(f"第{n}页空白")
        resources = page["/Resources"]
        objects = resources.get("/XObject",{})
        for name in re.findall(rb'/([^\s/]+)\s+Do\b', page.get_contents().get_data()):
            obj = objects["/"+name.decode("ascii")].get_object()
            if obj.get("/Subtype")=="/Image":
                pixels = obj.get_data()
                if "/DCTDecode" in str(obj.get("/Filter")):
                    with Image.open(BytesIO(pixels)) as bitmap:
                        pixels = bitmap.tobytes()
                image_content.append(((int(obj["/Width"]),int(obj["/Height"])),
                                      str(obj["/ColorSpace"]),hashlib.sha256(pixels).digest()))
        for font in resources.get("/Font",{}).get_object().values():
            font = font.get_object()
            if font.get("/Subtype") != "/TrueType":
                continue
            descriptor = font["/FontDescriptor"].get_object()
            if "/FontFile2" not in descriptor or "/ToUnicode" not in font:
                errors.append("未嵌入字体或缺少Unicode映射")
            embedded_fonts.add(str(font["/BaseFont"]).split("+")[-1])
        for ref in page.get("/Annots",[]):
            ann = ref.get_object()
            dest = ann.get("/Dest")
            if not dest or dest[1] != "/XYZ" or dest[0].idnum not in page_ids:
                errors.append(f"第{n}页链接目标失效")
                continue
            x0,y0,x1,y1 = map(float,ann["/Rect"])
            if not (0<=x0<x1<=W+.1 and 0<=y0<y1<=H+.1):
                errors.append(f"第{n}页链接框异常")
            link_pages.setdefault(n,[]).append((page_ids[dest[0].idnum],round(float(dest[3]),2)))
    md_anchors, all_images, counts = [], [], []
    repeated_headers = []
    for ix,path in enumerate(FILES):
        value,images = material(path)
        all_images.extend(images)
        raw = path.read_text(encoding="utf8")
        md_anchors.extend(int(m[1]) for m in re.finditer(r'<a id="pdf-(\d+)">',raw))
        first = positions[f"part-{ix}"][0]
        end = positions[f"part-{ix+1}"][0] if ix+1<len(FILES) else len(doc.pages)+1
        headers = {norm("".join(table_rows(b)[0])) for b in blocks(path) if b.startswith("|")}
        extracted = ""
        for n in range(first,end):
            chunk = actual_text[n]
            # 仅允许分页处的续表表头；源稿中本来就有的表头必须正常匹配。
            if n > first:
                for header in sorted(headers, key=len, reverse=True):
                    if chunk.startswith(header) and not value.startswith(header, len(extracted)):
                        chunk = chunk[len(header):]
                        repeated_headers.append([n, header])
                        break
            extracted += chunk
        if value != extracted:
            at = next((i for i,(a,b) in enumerate(zip(value,extracted)) if a!=b),min(len(value),len(extracted)))
            errors.append(f"{path.stem}第{at+1}字符起不符。译稿 {value[max(0,at-12):at+26]}，PDF {extracted[max(0,at-12):at+26]}，净字数 {len(value)}/{len(extracted)}")
        counts.append([path.stem,first,end-1,len(value)])
    if md_anchors != list(range(1,406)):
        errors.append("扫描页锚数、顺序或唯一性错误")
    sizes = []
    for name in all_images:
        with Image.open(name) as img:
            sizes.append(img.size)
    if sizes != [entry[0] for entry in image_content] or image_boxes != len(sizes):
        errors.append("图像的放置次序、数量或原始尺寸有差异")
    for name,(_,space,pixel_hash) in zip(all_images,image_content):
        mode = {"/DeviceRGB":"RGB","/DeviceGray":"L","/DeviceCMYK":"CMYK"}[space]
        with Image.open(name) as img:
            if hashlib.sha256(img.convert(mode).tobytes()).digest() != pixel_hash:
                errors.append("原图与PDF像素不符 "+name.name)
    index = next(p for p in FILES if p.name.startswith("09"))
    targets, label_errors = [], []
    printed = {}
    for p in FILES:
        mapping = re.findall(r'<a id="(pdf-\d+)"></a><!-- PDF page \d+; original page (\d+) -->',p.read_text(encoding="utf8"))
        printed.update(mapping)
    for m in LINK.finditer(index.read_text(encoding="utf8")):
        key = m[3]
        if m[1].isdecimal() and printed.get(key)!=m[1]:
            label_errors.append((m[1],key,printed.get(key)))
        pn,y = positions[key]
        targets.append((pn,round(y,2)))
    if label_errors:
        errors.append("索引显示页与原书不符 "+str(label_errors[:3]))
    ix = FILES.index(index)
    first,end = positions[f"part-{ix}"][0], positions[f"part-{ix+1}"][0]
    actual = [v for n in range(first,end) for v in link_pages.get(n,[])]
    def match(seq1,seq2):
        # 折行链接可能在PDF中有两个框，原书两页偶尔定位于中文同一行。
        compact = lambda seq:[v for v,_ in groupby(seq)]
        a,b = compact(seq1),compact(seq2)
        return len(a)==len(b) and all(x[0]==y[0] and abs(x[1]-y[1])<=.011 for x,y in zip(a,b))
    if not match(actual,targets) or len(actual)<len(targets):
        errors.append(f"索引链接目的地或次序不符 {len(actual)}/{len(targets)}")
    for prefix,srcfile in (("note-",next(p for p in FILES if p.name.startswith("01_"))),("call-",next(p for p in FILES if p.name.startswith("08_")))):
        j = FILES.index(srcfile)
        begin,end = positions[f"part-{j}"][0],positions[f"part-{j+1}"][0]
        actual_note_links = [v for pn in range(begin,end) for v in link_pages.get(pn,[])]
        expected = [(positions[f"{prefix}{i}"][0],round(positions[f"{prefix}{i}"][1],2)) for i in range(1,53)]
        if not match(actual_note_links,expected) or len(actual_note_links)<52:
            errors.append(f"第一章原注链接或返回链接不符 {prefix}")
    desired = [(positions[f"part-{ix}"][0],round(positions[f"part-{ix}"][1],2)) for ix in range(len(FILES))]
    toc_text = norm(doc.pages[1].extract_text())
    for i, title in enumerate(source["titles"]):
        if norm(title)+str(positions[f"part-{i}"][0]) not in toc_text:
            errors.append("目录所印页码有误 "+title)
    if not match(link_pages.get(2,[]),desired) or len(link_pages.get(2,[]))!=2*len(FILES):
        errors.append("目录页码或链接次序异常")
    expected_heads = [b.split(" ",1)[1] for p in FILES for b in blocks(p) if re.match(r'^#{1,2} ',b)]
    if [v.title for v in heads] != expected_heads:
        errors.append("书签文字或结构与章、节标题不符")
    if any(doc.get_destination_page_number(v)<0 for v in heads):
        errors.append("书签目标不存在")
    STAGE.mkdir(parents=True,exist_ok=True)
    bounds = STAGE / "文字边界.xhtml"
    with bounds.open("wb") as output:
        subprocess.run(["pdftotext","-bbox","-enc","UTF-8",str(pdf),"-"],stdout=output,check=True)
    xml = ET.parse(bounds)
    total_words = 0
    for n,page in enumerate(xml.findall(".//{*}page"),1):
        for word in page.findall("{*}word"):
            x0,y0,x1,y1 = [float(word.get(k)) for k in ("xMin","yMin","xMax","yMax")]
            if x0<8 or y0<8 or x1>W-8 or y1>H-8:
                errors.append(f"第{n}页文字越界 {word.text}")
            total_words += 1
    result = {"文件":pdf.relative_to(VOLUME).as_posix(),"字节":pdf.stat().st_size,"SHA256":digest,
              "页数":len(doc.pages),"分篇起止页与核对字符":counts,"分篇数":len(counts),
              "与分章稿逐字比较（去空白）":sum(x[-1] for x in counts),"扫描页锚":len(md_anchors),
              "图像（原序、尺寸、像素与边界）":len(sizes),"表格":sum(b.startswith("|") for p in FILES for b in blocks(p)),
              "索引词条":sum(bool(LINK.search(b)) and "（续）" not in b for b in blocks(index)),"跨页续列":sum("（续）" in b for b in blocks(index)),"索引引用及参见":len(targets),"已核原注双向链接对数":52,
              "续表重复表头":repeated_headers,"索引链接框":len(actual),"目录链接框":len(link_pages.get(2,[])),"书签":len(heads),
              "已嵌入的正文及回退字体":sorted(embedded_fonts),"边界检查词块":total_words,"问题":errors}
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in result.items() if k!="分篇起止页与核对字符"},ensure_ascii=False))
    return bool(errors)


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf",type=Path,default=STAGE/(NAME+".pdf"))
    ap.add_argument("--report",type=Path,default=STAGE/"自动核验.json")
    args = ap.parse_args()
    raise SystemExit(check(args.pdf.resolve(),args.report))
