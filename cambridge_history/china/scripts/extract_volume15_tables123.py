"""Preserve original table-page streams and native-pixel table crops, English source only."""
from pathlib import Path
from io import BytesIO
import json
from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha,write_new_or_identical

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'15 中华人民共和国下册（英文原书·缺第1章）.pdf'

def main():
    reader=PdfReader(SOURCE)
    for number,n,box in [(1,219,(170,300,1640,1560)),(2,221,(120,150,2570,1700)),(3,222,(170,300,1640,1810))]:
        ob=reader.pages[n-1]['/Resources']['/XObject']['/Im0'].get_object()
        assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
        assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
        width,height=int(ob['/Width']),int(ob['/Height'])
        stream=ob._data
        tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],height)
        original=ROOT/f'第十五卷/assets/table-{number:02d}-source-page-p{n}.tiff'
        cropped=ROOT/f'第十五卷/assets/table-{number:02d}-source-p{n}.png'
        with Image.open(BytesIO(tiff)) as im:
            im.load()
            assert im.mode=='1' and im.size==(width,height)
            strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
            assert strips==stream and int(im.tag_v2[259])==4
            write_new_or_identical(original,tiff)
            crop=im.crop(box)
            buffer=BytesIO();crop.save(buffer,format='PNG')
            png=buffer.getvalue()
            with Image.open(BytesIO(png)) as check:
                check.load()
                assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
            write_new_or_identical(cropped,png)
            pixels_sha=sha(crop.tobytes())
        record={'source_file':SOURCE.name,'source_sha256':sha(SOURCE.read_bytes()),'table_number':number,'source_pdf_page':n,'nominal_printed_page':n+78,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[width,height],'full_original_page_asset':original.relative_to(ROOT).as_posix(),'full_asset_sha256':sha(tiff),'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'cropped_table_asset':cropped.relative_to(ROOT).as_posix(),'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':[box[2]-box[0],box[3]-box[1]],'crop_pixels_sha256':pixels_sha,'resampled':False,'crop_png_lossless_roundtrip_verified':True,'note':'完整原始页XObject以不改压缩流的TIFF容器保留；PNG仅按列明原像素坐标裁去页眉及表外正文/空白，不重采样、不改表格文字或数值。重复在线版权页脚不属原XObject。'}
        target=ROOT/f'data/volume15/table-{number:02d}-source.json'
        write_new_or_identical(target,(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        print(json.dumps({'table':number,'asset':record['cropped_table_asset'],'crop_dimensions':record['crop_dimensions'],'original_stream_preserved':True},ensure_ascii=False))

if __name__=='__main__':main()
