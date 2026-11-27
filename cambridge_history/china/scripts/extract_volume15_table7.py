"""Preserve table 7's CCITT stream and native-pixel table/notes crop."""
from pathlib import Path
from io import BytesIO
import json
from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha,write_new_or_identical

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'15 中华人民共和国下册（英文原书·缺第1章）.pdf'
SOURCE_SHA='786f8b295c7c1984d8ab08e90ab83e1bb69dec938c70464731e5537bfbb26b53'
def main():
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    ob=PdfReader(SOURCE).pages[280]['/Resources']['/XObject']['/Im0'].get_object()
    assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
    assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
    w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
    assert (w,h)==(1774,2718)
    tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
    original=ROOT/'第十五卷/assets/table-07-source-page-p281.tiff'
    cropped=ROOT/'第十五卷/assets/table-07-source-p281.png';box=(150,300,1620,1470)
    with Image.open(BytesIO(tiff)) as im:
        im.load();assert im.mode=='1' and im.size==(w,h)
        strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
        assert strips==stream and int(im.tag_v2[259])==4
        write_new_or_identical(original,tiff)
        crop=im.crop(box);buf=BytesIO();crop.save(buf,format='PNG');png=buf.getvalue()
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
        write_new_or_identical(cropped,png);pixel_sha=sha(crop.tobytes())
    record={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'table_number':7,'source_pdf_page':281,'nominal_printed_page':359,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'full_original_page_asset':original.relative_to(ROOT).as_posix(),'full_asset_sha256':sha(tiff),'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'cropped_table_asset':cropped.relative_to(ROOT).as_posix(),'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':list(crop.size),'crop_pixels_sha256':pixel_sha,'resampled':False,'crop_png_lossless_roundtrip_verified':True,'english_transcription':'data/volume15/chapter04-table07-english.json','font_semantics':{'boldface':'members of the Standing Committee','capitals':'full members','others':'alternate members','parentheses':'probably politically dormant owing to age or illness'},'note':'完整原始页XObject以不改CCITT压缩流的TIFF容器保留；PNG按原像素坐标裁去页眉和表外正文，完整保留表题、说明、三栏、a/b注。不重采样、不改原字形或字体；本表字体含义与表6不同。两位技术读者据原图逐格复核；主技术代理已实际查看拟采用裁片。'}
    write_new_or_identical(ROOT/'data/volume15/table-07-source.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    candidate=json.loads((ROOT/'data/volume15/chapter04-table07-candidate-english.json').read_text(encoding='utf-8'))
    candidate['review_status']='经根代理授权采用；两位技术读者已逐项核对的英文技术转录，不含中文翻译。'
    candidate['applied']=True;candidate['source_assets']=record
    candidate['authorization']='301—323串行应用完成、当前724条后，根代理授权应用276—300核定候选及表7原资产入库。'
    write_new_or_identical(ROOT/'data/volume15/chapter04-table07-english.json',(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'asset':record['cropped_table_asset'],'dimensions':list(crop.size),'sha256':sha(png),'original_stream_preserved':True},ensure_ascii=False))
if __name__=='__main__':main()
