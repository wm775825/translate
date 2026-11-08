"""Preserve vol15 Maps4/5 original CCITT streams in reversible TIFF wrappers."""
from pathlib import Path
from io import BytesIO
import json
from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha, write_new_or_identical

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'15 中华人民共和国下册（英文原书·缺第1章）.pdf'
TMP=ROOT/'tmp/volume15/main-visual'

def main():
    reader=PdfReader(SOURCE)
    for number,n,caption in [(4,180,'Map4.The Sino-Soviet border'),(5,181,'Map5.Sino-Soviet clashes,March and August1969')]:
        page=reader.pages[n-1]
        ref=page['/Resources']['/XObject']['/Im0']
        ob=ref.get_object()
        assert ob['/Subtype']=='/Image' and ob['/Filter']=='/CCITTFaxDecode'
        assert ob['/BitsPerComponent']==1 and ob['/ColorSpace']=='/DeviceGray'
        assert '/Decode' not in ob
        params=ob['/DecodeParms']
        assert params['/K']==-1
        width,height=int(ob['/Width']),int(ob['/Height'])
        stream=ob._data
        tiff=CCITTFaxDecode.decode(stream,params,height)
        asset=ROOT/f'第十五卷/assets/map-{number:02d}-source-p{n:03d}.tiff'
        with Image.open(BytesIO(tiff)) as im:
            im.load()
            assert im.size==(width,height) and im.mode=='1'
            strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
            assert strips==stream and int(im.tag_v2[259])==4
            pixel_hash=sha(im.tobytes())
            write_new_or_identical(asset,tiff)
            derivatives={}
            boxes={'NW':(0,0,width//2+80,height//2+80),'NE':(width//2-80,0,width,height//2+80),'SW':(0,height//2-80,width//2+80,height),'SE':(width//2-80,height//2-80,width,height),'bottom':(0,height-350,width,height)}
            if number==5:
                boxes.update({'left-panel':(0,0,width//2,height),'right-panel':(width//2,0,width,height)})
            for label,box in boxes.items():
                target=TMP/f'map-{number:02d}-{label}-native-crop.png'
                buffer=BytesIO()
                im.crop(box).save(buffer,format='PNG')
                write_new_or_identical(target,buffer.getvalue())
                derivatives[label]={'path':target.relative_to(ROOT).as_posix(),'crop_box':list(box)}
        manifest={'source_file':SOURCE.name,'source_sha256':sha(SOURCE.read_bytes()),'source_pdf_page':n,'directory_map_number':number,'directory_printed_page':n+78,'nominal_inserted_printed_page':n+78,'caption':caption,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','xobject_indirect_id':ref.indirect_reference.idnum if getattr(ref,'indirect_reference',None) else None,'xobject_color_space':'/DeviceGray','bits_per_component':1,'pixel_dimensions':[width,height],'mode':'1','asset':asset.relative_to(ROOT).as_posix(),'asset_bytes':len(tiff),'asset_sha256':sha(tiff),'original_xobject_stream_bytes':len(stream),'original_xobject_stream_sha256':sha(stream),'tiff_strip_sha256':sha(strips),'tiff_strip_bytes_equal_original_xobject_stream':True,'tiff_compression_tag':4,'decoded_pixels_sha256':pixel_hash,'decode_parameters':{str(k):str(v) for k,v in params.items()},'exact_encoded_stream_preserved':True,'resampled':False,'image_recompressed':False,'extraction':'CCITTFaxDecode.decode仅给原Group4流加TIFF容器头；重新打开验证条带字节与原XObject._data逐字节相同。','review_derivatives':derivatives,'note':'保留完整原始XObject；重复在线版权页脚不属该图流，未纳入。页码数字及标签可读性另由视觉审计记录，不从邻页猜底图数字。'}
        output=ROOT/f'data/volume15/map-{number:02d}-source.json'
        write_new_or_identical(output,(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        print(json.dumps({'map':number,'asset':manifest['asset'],'size':manifest['pixel_dimensions'],'sha256':manifest['asset_sha256'],'stream_preserved':True},ensure_ascii=False))

if __name__=='__main__': main()
