"""Independently verify text coverage, page and note links, fonts and bounds."""
import collections
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def norm(s):
    return re.sub(r'\s+','',unicodedata.normalize('NFC',s))

def expected(markdown):
    """Identify visible units without going through the layout tokenizer."""
    parts = re.split(r'^## Seite (\d+)\s*$',markdown,flags=re.M)
    assert [int(i) for i in parts[1::2]]==list(range(1,97))
    for n,s in zip(parts[1::2],parts[2::2]):
        s=re.sub('^'+n+r'(?:\s+|$)','',s.strip())
        for row in s.splitlines():
            line=row.strip()
            if not line or re.match(r'^\|\s*:?-{2,}',line):
                continue
            if line.startswith('!['):
                yield int(n),re.fullmatch(r'!\[([^\]]+)\]\([^)]+\)',line)[1]
            elif line.startswith('|'):
                yield int(n),''.join(line.strip('|').split('|'))
            else:
                yield int(n),line.removeprefix('> ').replace('**','')

def main():
    read=lambda p:json.loads((ROOT/p).read_text('utf8'))
    manifest=read('reports/PDF构建清单.json')
    source=ROOT/manifest['maintenance_source']
    file=ROOT/manifest['pdf']
    assert sha(source)==manifest['markdown_sha256'] and sha(file)==manifest['sha256']
    assert sha(ROOT/'新教伦理与资本主义精神.pdf')==manifest['source_sha256']
    reader=PdfReader(str(file))
    assert len(reader.pages)==manifest['pages']
    errors=[]
    dests=reader.named_destinations
    refs=read('data/原注定位.json')['notes']
    assert set(refs)=={str(i) for i in range(1,467) if i!=78}
    assert {i for i,k in refs.items() if 'definition' in k}==set(map(str,range(1,59)))
    required={f'seite-{n}' for n in range(1,97)}
    required.update(f'{k}-{n}' for n in range(1,59) for k in ('note','ref'))
    for key in required:
        if key not in dests or not 0 <= reader.get_destination_page_number(dests[key]) < len(reader.pages):
            errors.append(['missing destination',key])
    pageids={p.indirect_reference.idnum:i for i,p in enumerate(reader.pages,1)}
    reached=collections.Counter()
    def location(dest):
        return (dest[0].idnum,tuple(dest[1:]))
    lookup=collections.defaultdict(list)
    for k,d in dests.items():
        lookup[location(d.dest_array)].append(k)
    total=0
    for page in reader.pages:
        for a in page.get('/Annots',[]):
            link=a.get_object()
            if link.get('/Subtype')!='/Link':
                continue
            target=link.get('/Dest')
            if target is None:
                errors.append(['unrecognized link',repr(link)])
                continue
            if isinstance(target,str):
                names=[target] if target in dests else []
            else:
                names=lookup.get(location(target),[])
            if not names:
                errors.append(['unresolved link',repr(target)])
            reached.update(names)
            total+=1
            x0,y0,x1,y1=map(float,link['/Rect'])
            if not (0<=x0<x1<=float(page.mediabox.width)+.01 and 0<=y0<y1<=float(page.mediabox.height)+.01):
                errors.append(['link rectangle',[x0,y0,x1,y1]])
            # A named target reached from the appropriate page verifies the direction too.
            here=pageids[page.indirect_reference.idnum]
            for nm in names:
                if re.fullmatch(r'(?:ref|note)-\d+',nm):
                    prefix,n=nm.split('-')
                    reverse=('note' if prefix=='ref' else 'ref')+'-'+n
                    if reader.get_destination_page_number(dests[reverse])+1!=here:
                        errors.append(['wrong note origin',nm,here])
    for n in range(1,59):
        for k in ('ref','note'):
            if reached[f'{k}-{n}']!=1:
                errors.append(['wrong backlink count',k,n,reached[f'{k}-{n}']])
    physical=[reader.get_destination_page_number(dests[f'seite-{n}'])+1 for n in range(1,97)]
    if physical!=sorted(physical) or physical!=list(manifest['source_pages'].values()):
        errors.append(['source order or pagination'])
    body=[]
    outside=0
    all_fonts=set()
    images=0
    callouts=[]
    with pdfplumber.open(file) as pdf:
        for i,page in enumerate(pdf.pages,1):
            # Read content-stream order. This keeps raised note numbers in their source position.
            content=[]
            images+=len(page.images)
            raised=[]
            def flush():
                if raised:
                    callouts.append(int(''.join(c['text'] for c in raised)))
                    raised.clear()
            for c in page.chars:
                all_fonts.add(c['fontname'])
                if c['text'].strip() and (c['x0']<53 or c['x1']>page.width-53 or c['top']<16 or c['bottom']>page.height-17):
                    outside+=1
                if 56<=c['top'] and c['bottom']<=page.height-52:
                    content.append(c['text'])
                    if c['size']<9 and c['text'].isdigit():
                        if raised and (abs(raised[-1]['x1']-c['x0'])>.2 or abs(raised[-1]['top']-c['top'])>.2):
                            flush()
                        raised.append(c)
                    else:
                        flush()
            flush()
            body.append(norm(''.join(content)))
            page.close()
    if images!=1 or sha(ROOT/'data/原书第1页资料卡.png')!=manifest['source_card_sha256']:
        errors.append(['source image',images])
    expected_order=[n for n in range(1,467) if n!=78]
    order=expected_order.index(148)
    # Seite 55 places the result before its explanatory clause in Chinese.
    expected_order[order:order+2]=[149,148]
    if callouts!=expected_order:
        errors.append(['raised reference sequence',len(callouts),[n for n in set(range(1,467))-{78} if n not in callouts][:12]])
    if outside:
        errors.append(['text outside bounds',outside])
    rendered=''.join(body)
    cursor=0
    missing=[]
    units=list(expected(source.read_text('utf8')))
    for n,s in units:
        needle=norm(s)
        pos=rendered.find(needle,cursor)
        if pos<0:
            missing.append([n,s[:65],len(needle)])
        else:
            cursor=pos+len(needle)
    if missing:
        errors.append(['missing or out-of-order text',missing])
    if '\ufffd' in rendered or '(cid:' in rendered or manifest['missing_glyphs']:
        errors.append(['missing glyph'])
    out={'file':manifest['pdf'],'sha256':sha(file),'maintenance_sha256':sha(source),'pages':len(reader.pages),
         'text_units_checked':len(units),'text_units_missing':len(missing),'text_bounds_violations':outside,
         'named_destinations':len(dests),'source_pages':len(physical),'original_callouts':len(callouts),'images':images,
         'linked_notes':58,'note_forward_and_back_links':116,'internal_links':total,'original_table_rows':7,
         'fonts':sorted(all_fonts),'missing_glyphs':manifest['missing_glyphs'],'all_checks_passed':not errors,'errors':errors}
    (ROOT/'reports/PDF自动校核.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({k:v for k,v in out.items() if k!='errors'},ensure_ascii=False))
    if errors:
        print(str(errors)[:1800])
        raise SystemExit(1)

if __name__=='__main__':
    main()