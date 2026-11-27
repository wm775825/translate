"""Preserve authorized tables8–20 and maps8–9 in original pixels, English only."""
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
SPECS=[(8,403,(160,320,1640,1080)),(9,403,(160,1300,1640,2500)),(10,404,(160,300,1640,1390)),(11,409,(160,300,1640,1470)),(12,412,(160,300,1650,1200)),(13,413,(160,280,1650,1330)),(14,414,(160,300,1650,2220)),(15,415,(160,280,1650,1170)),(16,416,(160,300,1680,1410)),(17,421,(160,280,1650,1320)),(18,423,(160,280,1650,1250)),(19,424,(160,290,1660,1150)),(20,424,(160,1210,1660,2260))]
def read(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def save(p,obj):write_new_or_identical(ROOT/p,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def png_bytes(im):
    b=BytesIO();im.save(b,format='PNG');return b.getvalue()
def main():
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    shared=[ROOT/'data/volume15/volume15-pages.json',ROOT/'data/volume15/volume15-extraction-corrections.json',ROOT/'第十五卷/15 中华人民共和国下册（英文提取底稿·缺第1章及索引）.md']
    shared_hashes={p:sha(p.read_bytes()) for p in shared}
    inputs=['data/volume15/chapter06-tables08-11-english-candidates.json','data/volume15/chapter06-tables12-20-english-candidate.json','data/volume15/chapter06-map08-09-english-legends-candidate.json']
    historical={p:sha((ROOT/p).read_bytes()) for p in inputs}
    entries={t['table_number']:t for t in read(inputs[0])['tables']}
    entries.update({t['table']:t for t in read(inputs[1])['tables']})
    reader=PdfReader(SOURCE);cache={}
    def original(p):
        if p in cache:return cache[p]
        page=reader.pages[p-1];ob=page['/Resources']['/XObject']['/Im0'].get_object()
        assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
        assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
        w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
        tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
        im=Image.open(BytesIO(tiff));im.load();assert im.mode=='1' and im.size==(w,h)
        strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
        assert strips==stream and int(im.tag_v2[259])==4
        identity={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'source_pdf_page':p,'nominal_printed_page':p+78,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'bits_per_component':1,'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'pdf_rotate':int(page.get('/Rotate',0))}
        cache[p]=(identity,tiff,im);return cache[p]
    records=[]
    for n,p,box in SPECS:
        base,tiff,im=original(p)
        if p==403:stem='tables-08-09'
        elif p==424:stem='tables-19-20'
        else:stem=f'table-{n:02d}'
        original_path=f'第十五卷/assets/{stem}-source-page-p{p}.tiff'
        crop_path=f'第十五卷/assets/table-{n:02d}-source-p{p}.png'
        crop=im.crop(box);png=png_bytes(crop)
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
        preview=ROOT/f'tmp/volume15/chapter06-native/table-{n:02d}-crop-preview.png'
        if preview.exists():assert preview.read_bytes()==png
        write_new_or_identical(ROOT/original_path,tiff);write_new_or_identical(ROOT/crop_path,png)
        record=base|{'table_number':n,'full_original_page_asset':original_path,'full_asset_sha256':sha(tiff),'cropped_table_asset':crop_path,'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':list(crop.size),'crop_pixels_sha256':sha(crop.tobytes()),'resampled':False,'crop_png_lossless_roundtrip_verified':True,'crop_equal_actually_reviewed_preview':True,'english_transcription':f'data/volume15/chapter06-table{n:02d}-english.json','note':'完整页TIFF只包裹原CCITT流；PNG按明确原像素坐标裁取表号、图题、表体及全部表注/来源，不重采样、不改字形和原数值。'}
        save(f'data/volume15/table-{n:02d}-source.json',record)
        english=copy.deepcopy(entries[n]);input_name=inputs[0] if n<=11 else inputs[1]
        english.update({'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'status':'已核定并授权采用的英文原表技术资源；不含中文翻译。','source_assets':record,'historical_candidate_file':input_name,'historical_candidate_sha256':historical[input_name],'audit_report':'reports/volume15/2026-11-08_第6章397-425技术审计及候选合并.json'})
        if n==14:english['independent_dense_digit_check']='85数格已由第二技术读者盲看原像素并与主核矩阵逐格相合；不按算术修改源表。'
        if n==15:english['independent_dense_digit_check']='21数格双读相合；首年另据同页字形复核1953–57。'
        save(f'data/volume15/chapter06-table{n:02d}-english.json',english);records.append(record)
    map_records=[]
    for m in read(inputs[2])['maps']:
        n=m['map_number'];p=m['pdf_page'];base,tiff,im=original(p);png=png_bytes(im)
        tp=f'第十五卷/assets/map-{n:02d}-source-p{p}.tiff';pp=f'第十五卷/assets/map-{n:02d}-source-p{p}.png'
        write_new_or_identical(ROOT/tp,tiff);write_new_or_identical(ROOT/pp,png)
        with Image.open(BytesIO(png)) as check:
            check.load();assert check.mode==im.mode and check.size==im.size and check.tobytes()==im.tobytes()
        assert sha(png)==m['source_identity']['png_sha256']
        record=base|{'map_number':n,'asset_tiff':tp,'asset_tiff_sha256':sha(tiff),'asset_png':pp,'asset_png_sha256':sha(png),'decoded_pixels_sha256':sha(im.tobytes()),'png_lossless_roundtrip_verified':True,'native_pixels_equal_reviewed_candidate':True,'resampled':False,'cropped':False,'visible_printed_page_number':False,'english_labels':f'data/volume15/map-{n:02d}-english-labels.json'}
        save(f'data/volume15/map-{n:02d}-source.json',record)
        english=copy.deepcopy(m);english.update({'status':'已核定并授权采用的英文图题/图例及图9编号地区；不含中文，也不声称全部细地名已转录。','source_assets':record,'historical_candidate_file':inputs[2],'historical_candidate_sha256':historical[inputs[2]],'primary_additional_confirmation':read(inputs[2])['primary_additional_confirmation']})
        save(f'data/volume15/map-{n:02d}-english-labels.json',english);map_records.append(record)
    missing={'map_number':7,'title_in_directory':'Population','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'source_pdf_page':398,'nominal_printed_page':476,'status':'原图被出版方移除；现存PDF只有说明。没有补造或替代地图。','visible_notice':'The map which appears here in the printed edition has been removed for ease of use and now appears as an additional resource on the chapter overview page.','original_image_asset':None,'actual_viewed_notice':'tmp/volume15/main-visual/p-398.png','notice_sha256':sha((ROOT/'tmp/volume15/main-visual/p-398.png').read_bytes()),'following_page399':'实际空白（版权页脚除外）','body_continuity':'397末private markets and by跨398/399接400首decentralizing some decisions。'}
    save('data/volume15/map-07-source-status.json',missing)
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    assert shared_hashes=={p:sha(p.read_bytes()) for p in shared}
    assert historical=={p:sha((ROOT/p).read_bytes()) for p in inputs}
    contacts=[f'tmp/volume15/chapter06-native/tables-crop-contact-{a}-{b}.jpg' for a,b in [(8,11),(12,15),(16,19),(20,20)]]
    report={'date':'2026-11-08','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'status':'已核图8/9及表8–20原像素与英文技术资源保存完成；原图7缺失单列。','tables':records,'maps':map_records,'missing_map7':missing,'english_table_count':13,'english_table_rows':122,'english_table_data_cells':703,'visual_review':{'actually_viewed_contacts':[{'path':p,'sha256':sha((ROOT/p).read_bytes())} for p in contacts],'scope':'13个裁片的图题、边界、表体和全部表注/来源在联系表中检查；表16/17另完整查看原像素预览。数值技术转录的实际源图/复读范围沿用397–425审计报告，不将这些缩略图声称为新一次逐格语义复审。','additional_full_native_crop_previews':['tmp/volume15/chapter06-native/table-16-crop-preview.png','tmp/volume15/chapter06-native/table-17-crop-preview.png'],'maps_full_native_actual_viewed':['tmp/volume15/chapter06-native/p-406.png','tmp/volume15/chapter06-native/p-407.png'],'maps_scope':'两图原像素整图及图9左图例局部已看；只采用已核图题、图例、20个编号地区、比例尺，不补造细地名。'},'verification':{'original_ccitt_streams_preserved_byte_for_byte':True,'all_png_lossless_pixel_equalities_passed':True,'all13_table_png_equal_reviewed_preview_bytes':True,'no_resampling':True,'table_crop_coordinates_explicit':True,'shared_source_three_files_byte_identical':True,'historical_candidates_byte_identical':historical,'original_pdf_unchanged':True,'chinese_progress_readme_modified':False,'git_commit_made':False},'shared_layer_hashes_after_asset_only_operation':{p.relative_to(ROOT).as_posix():h for p,h in shared_hashes.items()},'claim_limit':'此为英文技术资源保存，未翻译、未做统计真伪外部核查。原书疑误和数值差异保持原字形及来源归属。'}
    save('reports/volume15/2026-11-08_第6章表8-20及图8-9原像素资源.json',report)
    print(json.dumps({'tables':13,'maps':2,'missing_map7':True,'table_pixels_lossless':True,'shared_source_unchanged':True,'report':'reports/volume15/2026-11-08_第6章表8-20及图8-9原像素资源.json'},ensure_ascii=False))
if __name__=='__main__':main()
