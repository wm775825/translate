"""Render the verified trial PDF with Poppler and make numbered contact sheets."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pages',type=int,nargs='*',default=[])
    parser.add_argument('--contacts',action='store_true')
    args=parser.parse_args()
    m=json.loads((ROOT/'reports/PDF构建清单.json').read_text('utf8'))
    pdf=ROOT/m['pdf']
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==m['sha256']
    output=ROOT/'tmp/pdfs/render'/m['sha256'][:12]
    output.mkdir(parents=True,exist_ok=True)
    poppler=os.environ.get('TRANSLATIONS_POPPLER') or shutil.which('pdftoppm')
    if not poppler:
        raise RuntimeError('Set TRANSLATIONS_POPPLER to the pdftoppm executable.')
    if args.contacts:
        subprocess.run([poppler,'-scale-to','310','-png',str(pdf),str(output/'thumb')],check=True)
        thumbs=sorted(output.glob('thumb-*.png'),key=lambda p:int(p.stem.split('-')[1]))
        assert len(thumbs)==m['pages']
        for first in range(0,len(thumbs),12):
            batch=thumbs[first:first+12]
            sheet=Image.new('RGB',(4*218,((len(batch)+3)//4)*325),'#e3e4e3')
            draw=ImageDraw.Draw(sheet)
            for j,p in enumerate(batch):
                x,y=(j%4)*218,(j//4)*325
                draw.text((x+4,y+2),str(first+j+1),fill='black')
                with Image.open(p) as im:
                    im.thumbnail((210,300))
                    sheet.paste(im,(x+(218-im.width)//2,y+20))
            sheet.save(output/f'contact-{first+1:03}-{first+len(batch):03}.png')
    for n in sorted(set(args.pages)):
        if not 1<=n<=m['pages']:
            raise ValueError(n)
        subprocess.run([poppler,'-f',str(n),'-l',str(n),'-scale-to','1500','-png','-singlefile',
                        str(pdf),str(output/f'page-{n:03}')],check=True)
    print(output)

if __name__=='__main__':
    main()