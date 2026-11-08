"""Save authorized tables21–28/maps10–11 without resampling or source edits."""
from pathlib import Path
from io import BytesIO
import json,copy
from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha,write_new_or_identical
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'15 中华人民共和国下册（英文原书·缺第1章）.pdf'
SOURCE_SHA='786f8b295c7c1984d8ab08e90ab83e1bb69dec938c70464731e5537bfbb26b53'
SPECS=[(21,429,(160,300,1640,1430)),(22,429,(160,1470,1640,2150)),(23,439,(160,300,1650,1160)),(24,440,(160,300,1650,1750)),(25,442,(160,300,1650,1850)),(26,445,(160,300,1650,1280)),(27,451,(160,300,1650,1010)),(28,456,(160,300,1650,1050))]
def read(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def save(p,o):write_new_or_identical(ROOT/p,(json.dumps(o,ensure_ascii=False,indent=2)+'\n').encode())
def png_bytes(im):
    b=BytesIO();im.save(b,format='PNG');return b.getvalue()
def main():
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    shared=[ROOT/'data/volume15/volume15-pages.json',ROOT/'data/volume15/volume15-extraction-corrections.json',ROOT/'第十五卷/15 中华人民共和国下册（英文提取底稿·缺第1章及索引）.md']
    before={p:sha(p.read_bytes()) for p in shared}
    inputs=['data/volume15/chapter06-tables21-25-english-candidates.json','data/volume15/chapter06-tables26-28-english-candidates.json','data/volume15/chapter06-map10-11-english-legends-candidate.json']
    historical={p:sha((ROOT/p).read_bytes()) for p in inputs}
    early=read(inputs[0]);late=read(inputs[1]);maps=read(inputs[2])
    entries={t['table_number']:t for t in early['tables']+late['tables']}
    reader=PdfReader(SOURCE);cache={}
    def original(p):
        if p in cache:return cache[p]
        page=reader.pages[p-1];ob=page['/Resources']['/XObject']['/Im0'].get_object()
        assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
        assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
        w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
        tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
        im=Image.open(BytesIO(tiff));im.load();assert im.mode=='1' and im.size==(w,h)
        assert b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))==stream
        assert int(im.tag_v2[259])==4
        tmp=ROOT/f'tmp/volume15/chapter06-native/p-{p}.png'
        if tmp.exists():
            with Image.open(tmp) as old:
                old.load();assert old.mode==im.mode and old.size==im.size and old.tobytes()==im.tobytes()
        identity={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'source_pdf_page':p,'nominal_printed_page':p+78,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'bits_per_component':1,'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'native_pixels_equal_reviewed_candidate':True,'pdf_rotate':int(page.get('/Rotate',0))}
        cache[p]=(identity,tiff,im);return cache[p]
    records=[]
    for n,p,box in SPECS:
        base,tiff,im=original(p);stem='tables-21-22' if p==429 else f'table-{n:02d}'
        tp=f'第十五卷/assets/{stem}-source-page-p{p}.tiff';pp=f'第十五卷/assets/table-{n:02d}-source-p{p}.png'
        crop=im.crop(box);png=png_bytes(crop)
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
        preview=ROOT/f'tmp/volume15/chapter06-native/table-{n:02d}-crop-preview.png'
        assert preview.read_bytes()==png
        write_new_or_identical(ROOT/tp,tiff);write_new_or_identical(ROOT/pp,png)
        record=base|{'table_number':n,'full_original_page_asset':tp,'full_asset_sha256':sha(tiff),'cropped_table_asset':pp,'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':list(crop.size),'crop_pixels_sha256':sha(crop.tobytes()),'resampled':False,'crop_png_lossless_roundtrip_verified':True,'crop_equal_actually_reviewed_preview':True,'english_transcription':f'data/volume15/chapter06-table{n:02d}-english.json','note':'原始页TIFF保留CCITT流；PNG在原像素中裁取表号、表题、表体及完整表注/来源，不重采样、不改数值、字形或源行序。'}
        save(f'data/volume15/table-{n:02d}-source.json',record)
        adopted=copy.deepcopy(entries[n]);adopted.pop('applied',None)
        source_candidate=inputs[0] if n<=25 else inputs[1]
        adopted.update({'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'status':'已核并授权采用的英文原表技术资源；不含中文译文。','source_assets':record,'historical_candidate_file':source_candidate,'historical_candidate_sha256':historical[source_candidate],'audit_report':'reports/volume15/2026-11-08_第6章426-461技术审计及候选合并.json'})
        if n>=26:adopted['independent_numeric_reading']=late['independent_source_pixel_reading']
        save(f'data/volume15/chapter06-table{n:02d}-english.json',adopted);records.append(record)
    map_records=[]
    for m in maps['maps']:
        n=m['map_number'];p=m['pdf_page'];base,tiff,im=original(p);png=png_bytes(im)
        tp=f'第十五卷/assets/map-{n:02d}-source-p{p}.tiff';pp=f'第十五卷/assets/map-{n:02d}-source-p{p}.png'
        assert sha(png)==m['source_identity']['png_sha256']
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==im.mode and check.size==im.size and check.tobytes()==im.tobytes()
        write_new_or_identical(ROOT/tp,tiff);write_new_or_identical(ROOT/pp,png)
        record=base|{'map_number':n,'asset_tiff':tp,'asset_tiff_sha256':sha(tiff),'asset_png':pp,'asset_png_sha256':sha(png),'decoded_pixels_sha256':sha(im.tobytes()),'png_lossless_roundtrip_verified':True,'resampled':False,'cropped':False,'visible_printed_page_number':False,'english_labels':f'data/volume15/map-{n:02d}-english-labels.json','body_continuity':'425末grew from跨426/427两图接428首8.8 million tons in1978...，不割裂同一句。'}
        save(f'data/volume15/map-{n:02d}-source.json',record)
        adopted=copy.deepcopy(m);adopted.pop('applied',None)
        adopted.update({'status':'已核并授权采用的英文图题/图例及清晰分类地名；不含中文，不声称图10全部细地名均已转录。','source_assets':record,'historical_candidate_file':inputs[2],'historical_candidate_sha256':historical[inputs[2]],'source_caution':maps['source_caution']})
        save(f'data/volume15/map-{n:02d}-english-labels.json',adopted);map_records.append(record)
    assert before=={p:sha(p.read_bytes()) for p in shared}
    assert historical=={p:sha((ROOT/p).read_bytes()) for p in inputs}
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    contacts=[f'tmp/volume15/chapter06-native/tables-crop-contact-{a}-{b}.jpg' for a,b in [(21,24),(25,28)]]
    report={'date':'2026-11-08','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'scope':'表21–28及图10/11正式原像素和英文技术资源，不涉及中文。','tables':records,'maps':map_records,'table_count':8,'table_data_rows':62,'table_data_cells':237,'maps_count':2,'source_cautions':{'table26':'1972点年行在1971–75区间行之前，153后原印冒号，原行序及标点保留。','table25':'a–e完整原表注及源文公式/语法保留，不按算术重算残差。','map11':maps['source_caution']},'actual_visual_review':{'contacts':[{'path':p,'sha256':sha((ROOT/p).read_bytes())} for p in contacts],'scope':'主核实际看两张联系表，检查8个裁片表号、表题、表体、完整表注和来源界限；也实际查看429/439/440/442及426/427原像素整图。25–28的数值复读范围见426–461技术审计，不以裁片联系表冒称新增逐格语义复核。','full_native_views':[f'tmp/volume15/chapter06-native/p-{p}.png' for p in [429,439,440,442,426,427]],'independent_crop_boundary_review':'待另行追加独立报告；本记录不预先声称已完成。'},'verification':{'all_original_ccitt_streams_preserved_byte_for_byte':True,'all_png_lossless_pixel_equality':True,'table_png_equal_reviewed_preview_bytes':True,'no_resampling':True,'explicit_native_crop_coordinates':True,'shared_source_three_files_byte_identical':True,'historical_candidates_byte_identical':historical,'original_pdf_unchanged':True,'chinese_progress_readme_written':False,'git_commit_made':False},'shared_source_hashes_after_asset_only_operation':{p.relative_to(ROOT).as_posix():h for p,h in before.items()},'claim_limit':'英文提取和资源保存不等于翻译或统计事实复核。第6章图7仍为出版方移除说明，未补造地图。'}
    save('reports/volume15/2026-11-08_第6章表21-28及图10-11原像素资源.json',report)
    print(json.dumps({'tables':8,'rows':62,'cells':237,'maps':2,'source_unchanged':True,'shared_layer_unchanged':True,'report':'reports/volume15/2026-11-08_第6章表21-28及图10-11原像素资源.json'},ensure_ascii=False))
if __name__=='__main__':main()
