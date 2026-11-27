"""Preserve table 6's original CCITT stream and a lossless native-pixel crop."""
from pathlib import Path
from io import BytesIO
import json
from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha, write_new_or_identical

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'15 中华人民共和国下册（英文原书·缺第1章）.pdf'
SOURCE_SHA='786f8b295c7c1984d8ab08e90ab83e1bb69dec938c70464731e5537bfbb26b53'

def main():
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    ob=PdfReader(SOURCE).pages[265]['/Resources']['/XObject']['/Im0'].get_object()
    assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
    assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
    w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
    assert (w,h)==(1785,2714)
    tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
    original=ROOT/'第十五卷/assets/table-06-source-page-p266.tiff'
    cropped=ROOT/'第十五卷/assets/table-06-source-p266.png'
    box=(170,280,1640,2240)
    with Image.open(BytesIO(tiff)) as im:
        im.load();assert im.mode=='1' and im.size==(w,h)
        strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
        assert strips==stream and int(im.tag_v2[259])==4
        write_new_or_identical(original,tiff)
        crop=im.crop(box);buf=BytesIO();crop.save(buf,format='PNG');png=buf.getvalue()
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
        write_new_or_identical(cropped,png)
        pixel_sha=sha(crop.tobytes())
    record={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'table_number':6,'source_pdf_page':266,'nominal_printed_page':344,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'full_original_page_asset':original.relative_to(ROOT).as_posix(),'full_asset_sha256':sha(tiff),'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'cropped_table_asset':cropped.relative_to(ROOT).as_posix(),'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':list(crop.size),'crop_pixels_sha256':pixel_sha,'resampled':False,'crop_png_lossless_roundtrip_verified':True,'english_transcription':'data/volume15/chapter04-table06-english.json','font_semantics':{'boldface':'new entrants into the Politburo','capitals':'promotions within the Politburo as of the Ninth Congress'},'note':'完整原始页XObject以不改CCITT压缩流的TIFF容器保留；PNG按列明原像素坐标裁去页眉和表外正文，不重采样、不改原字形、粗体或大写。主技术代理已查看裁片；候选转录另经独立第二技术读者逐项复核。'}
    write_new_or_identical(ROOT/'data/volume15/table-06-source.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    candidate=json.loads((ROOT/'data/volume15/chapter04-table06-candidate-english.json').read_text(encoding='utf-8'))
    candidate['status']='经根代理授权采用的原书英文技术转录；不含中文翻译。历史候选记录原样保留。'
    candidate['application_authorization']='根代理在227—250应用完成后授权251—275修复及表6原图入assets。'
    candidate['source_assets']=record
    candidate['independent_review_report']='reports/volume15/2026-11-08_表6独立技术复核.json'
    write_new_or_identical(ROOT/'data/volume15/chapter04-table06-english.json',(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'asset':record['cropped_table_asset'],'dimensions':list(crop.size),'sha256':sha(png),'original_stream_preserved':True},ensure_ascii=False))

if __name__=='__main__':main()
