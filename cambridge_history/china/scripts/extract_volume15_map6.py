"""Save map 6's unaltered CCITT stream and decoded native pixels, English only."""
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
    tracked=[ROOT/'data/volume15/volume15-pages.json',ROOT/'data/volume15/volume15-extraction-corrections.json',ROOT/'第十五卷/15 中华人民共和国下册（英文提取底稿·缺第1章及索引）.md']
    hashes={p:sha(p.read_bytes()) for p in tracked}
    candidate_path=ROOT/'data/volume15/chapter05-map06-candidate-english.json'
    candidate_bytes=candidate_path.read_bytes();candidate=json.loads(candidate_bytes)
    assert candidate['source_sha256']==SOURCE_SHA
    p=PdfReader(SOURCE).pages[367];ob=p['/Resources']['/XObject']['/Im0'].get_object()
    assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
    assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
    w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
    assert (w,h)==(2870,1959)
    tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
    tiff_path=ROOT/'第十五卷/assets/map-06-source-p368.tiff'
    png_path=ROOT/'第十五卷/assets/map-06-source-p368.png'
    with Image.open(BytesIO(tiff)) as im:
        im.load();assert im.mode=='1' and im.size==(w,h)
        strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]));assert strips==stream and int(im.tag_v2[259])==4
        pixel_sha=sha(im.tobytes());buf=BytesIO();im.save(buf,format='PNG');png=buf.getvalue()
        with Image.open(ROOT/candidate['native_image']) as old:
            old.load();assert old.mode==im.mode and old.size==im.size and old.tobytes()==im.tobytes()
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==im.mode and check.size==im.size and check.tobytes()==im.tobytes()
    write_new_or_identical(tiff_path,tiff);write_new_or_identical(png_path,png)
    record={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'map_number':6,'source_pdf_page':368,'nominal_printed_page':446,'visible_printed_page_number':False,'pdf_mediabox':[float(v) for v in p.mediabox],'pdf_rotate':int(p.get('/Rotate',0)),'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'bits_per_component':1,'asset_tiff':tiff_path.relative_to(ROOT).as_posix(),'asset_tiff_sha256':sha(tiff),'asset_png':png_path.relative_to(ROOT).as_posix(),'asset_png_sha256':sha(png),'original_xobject_stream_bytes':len(stream),'original_xobject_stream_sha256':sha(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'decoded_pixels_sha256':pixel_sha,'native_pixels_equal_previously_reviewed_candidate':True,'png_lossless_pixel_equality':True,'resampled':False,'cropped':False,'english_labels':'data/volume15/map-06-english-labels.json','body_continuity':'物理367正文末first “proxy war”越过368全页地图，续369首between the Soviet Union and China。','note':'TIFF只包裹原CCITT压缩流；PNG是同一1位原像素解码图，不裁切、不重采样、不描绘或改标签。'}
    write_new_or_identical(ROOT/'data/volume15/map-06-source.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    english=dict(candidate)
    english['status']='已据图核定的英文标签/定位技术资源；不含中文译名。历史候选文件保持原身份。'
    english['source_assets']=record
    english['historical_candidate_file']=candidate_path.relative_to(ROOT).as_posix()
    english['historical_candidate_sha256']=sha(candidate_bytes)
    english['primary_auditor_additional_visual_review']={'actually_viewed':[x['path'] for x in candidate['crops']],'result':'实际查看原像素西部/东部/图例及图题三块，17个地理标签、5个被占省会星号、4项图例、比例尺和17 February–5 March 1979图题与候选一致；不补外部地名或日期。'}
    english['legend_symbols']=[{'text':candidate['legend'][0],'symbol':'heavy black arrow'},{'text':candidate['legend'][1],'symbol':'solid star'},{'text':candidate['legend'][2],'symbol':'single line with cross-ticks'},{'text':candidate['legend'][3],'symbol':'double broken line'}]
    write_new_or_identical(ROOT/'data/volume15/map-06-english-labels.json',(json.dumps(english,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    assert candidate_path.read_bytes()==candidate_bytes
    assert all(sha(p.read_bytes())==v for p,v in hashes.items())
    report={'date':'2026-11-08','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'scope':'地图6原始像素/压缩流保存及已核英文标签采用，不涉及中文。','source_record':'data/volume15/map-06-source.json','english_record':'data/volume15/map-06-english-labels.json','assets':record,'actual_visual_review':english['primary_auditor_additional_visual_review'],'prior_independent_review':'reports/volume15/2026-11-08_第5章源页351-375技术审计.json','caption':candidate['caption'],'legend':candidate['legend'],'visible_geographical_label_count':17,'captured_capital_stars':candidate['captured_capital_stars'],'verification':{'original_ccitt_stream_preserved_byte_for_byte':True,'native_pixels_equal_previously_reviewed_source':True,'png_lossless_roundtrip':True,'no_resampling_or_cropping':True,'shared_source_three_files_byte_identical':True,'historical_candidate_file_byte_identical':True,'chinese_progress_readme_modified':False,'original_pdf_modified':False,'git_commit_made':False},'claim_limit':'只按图上实际标签及符号记录；未做中文译名、地理或战史事实改订。'}
    write_new_or_identical(ROOT/'reports/volume15/2026-11-08_地图6原像素及英文标签资源.json',(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'dimensions':[w,h],'tiff':record['asset_tiff'],'tiff_sha256':record['asset_tiff_sha256'],'png':record['asset_png'],'png_sha256':record['asset_png_sha256'],'original_stream_preserved':True,'english':'data/volume15/map-06-english-labels.json'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
