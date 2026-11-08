"""Preserve table 4/5 original image streams, typography and verified English data."""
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
    shared=[ROOT/'data/volume15/volume15-pages.json',ROOT/'data/volume15/volume15-extraction-corrections.json',ROOT/'第十五卷/15 中华人民共和国下册（英文提取底稿·缺第1章及索引）.md']
    shared_hashes={p:sha(p.read_bytes()) for p in shared}
    reader=PdfReader(SOURCE)
    manifests=[]
    specs=[(4,230,(170,260,1640,2510),'chapter04-table04-candidate-english-second-reader.json'),(5,249,(170,300,1630,1780),'chapter04-table05-english-primary.json')]
    for t,n,box,english_tmp in specs:
        ob=reader.pages[n-1]['/Resources']['/XObject']['/Im0'].get_object()
        assert ob['/Filter']=='/CCITTFaxDecode' and ob['/BitsPerComponent']==1
        assert ob['/ColorSpace']=='/DeviceGray' and '/Decode' not in ob
        w,h=int(ob['/Width']),int(ob['/Height']);stream=ob._data
        assert (w,h)==({4:(1797,2711),5:(1776,2702)}[t])
        tiff=CCITTFaxDecode.decode(stream,ob['/DecodeParms'],h)
        original=ROOT/f'第十五卷/assets/table-{t:02d}-source-page-p{n}.tiff'
        cropped=ROOT/f'第十五卷/assets/table-{t:02d}-source-p{n}.png'
        with Image.open(BytesIO(tiff)) as im:
            im.load();assert im.mode=='1' and im.size==(w,h)
            strips=b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))
            assert strips==stream and int(im.tag_v2[259])==4
            write_new_or_identical(original,tiff)
            crop=im.crop(box);buf=BytesIO();crop.save(buf,format='PNG');png=buf.getvalue()
            with Image.open(BytesIO(png)) as check:
                check.load();assert check.mode==crop.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
            write_new_or_identical(cropped,png);pixel_sha=sha(crop.tobytes())
        proposal=ROOT/f'tmp/volume15/main-visual/table-{t:02d}-crop-proposed-p{n}.png'
        assert proposal.read_bytes()==png
        english_path=f'data/volume15/chapter04-table{t:02d}-english.json'
        record={'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'table_number':t,'source_pdf_page':n,'nominal_printed_page':n+78,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','pixel_dimensions':[w,h],'full_original_page_asset':original.relative_to(ROOT).as_posix(),'full_asset_sha256':sha(tiff),'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'tiff_strip_bytes_equal_original_stream':True,'original_stream_preserved':True,'cropped_table_asset':cropped.relative_to(ROOT).as_posix(),'cropped_table_asset_sha256':sha(png),'crop_box_native_pixels':list(box),'crop_dimensions':list(crop.size),'crop_pixels_sha256':pixel_sha,'resampled':False,'crop_png_lossless_roundtrip_verified':True,'crop_equals_actually_viewed_proposal_byte_for_byte':True,'english_transcription':english_path,'note':'完整页原始CCITT压缩流以TIFF容器保存；PNG仅按原像素裁切，不重采样，保留字体、变音符、注标和全部表注。表5裁片不含表后正文及原注78。两位技术读者各自逐项看原图核对，不修改共有英文提取。'}
        write_new_or_identical(ROOT/f'data/volume15/table-{t:02d}-source.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        english=json.loads((ROOT/'tmp/volume15'/english_tmp).read_text(encoding='utf-8'))
        english['source_assets']=record
        english['permanent_assets_written']=True
        english['applied_to_shared_extraction']=False
        english['english_source_resource_status']='已据原图逐项核定的完整英文技术资源；根代理负责中文翻译。未改共有pages、修复层或英文整卷底稿。'
        if t==4:
            english['primary_auditor_independent_review']={'actual_viewed':['tmp/volume15/main-visual/table-04-source-page-p230.png',proposal.relative_to(ROOT).as_posix()],'result':'逐项对照25名主表人名/职务/字体、组序2+3+16+4、三处a呼应、Actual ranking的8行普通体、四分项Note及a/b注；未发现转录差异。','counts_confirmed':english['counts'],'critical_scope_note':'主表字体三类只按本表说明；Actual ranking区8行全部普通体，不能继承主表同名的粗体。'}
        else:
            english['independent_second_reader_review']={'actual_viewed':['tmp/volume15/main-visual/table-05-source-page-p249.png',proposal.relative_to(ROOT).as_posix()],'result':'独立逐项对照20人、姓名变音符、角色case/Dept./dept标点、0190前导0、括号问号、分组及a4/b5/c2和三条注全文；无差异。'}
        write_new_or_identical(ROOT/english_path,(json.dumps(english,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        manifests.append(record)
        print(json.dumps({'table':t,'crop':record['cropped_table_asset'],'dimensions':list(crop.size),'sha256':sha(png),'original_stream_preserved':True,'english':english_path},ensure_ascii=False))
    assert all(sha(p.read_bytes())==digest for p,digest in shared_hashes.items())
    report={'date':'2026-11-08','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'scope':'表4及表5原图提取、完整英文数据及独立技术核对；不含翻译，不是本章正文语义复审。','tables':manifests,'table4_typography':{'main_membership_count':25,'groups':[2,3,16,4],'ordinary_1956_1958':9,'capitals_added_1966':3,'boldface_added_after_ninth_congress':13,'actual_ranking_separate':{'rows':8,'all_ordinary':True,'not_inherit_main_name_styles':True}},'table5_counts':{'people':20,'top':2,'allies_politburo':4,'allies_others':1,'joint_fleet':13,'marker_a':4,'marker_b':5,'marker_c':2},'independent_reviews':{'table4':'第二技术读者独立转录；主技术代理完整看原始图及拟裁片，逐项比对英文数据无差异。','table5':'主技术代理独立转录；第二技术读者完整看原始图及拟裁片，逐项比对英文数据无差异。'},'actually_viewed':{'primary':['tmp/volume15/main-visual/table-04-source-page-p230.png','tmp/volume15/main-visual/table-05-source-page-p249.png','tmp/volume15/main-visual/table-04-crop-proposed-p230.png','tmp/volume15/main-visual/table-05-crop-proposed-p249.png'],'second_reader':['tmp/volume15/main-visual/detail-p-230.png','tmp/volume15/main-visual/table-04-source-page-p230.png','tmp/volume15/main-visual/table-05-source-page-p249.png','tmp/volume15/main-visual/table-05-crop-proposed-p249.png']},'verification':{'original_strip_byte_equality':True,'native_pixels_no_resampling':True,'lossless_png_roundtrip':True,'permanent_crops_equal_viewed_proposals':True,'shared_source_three_files_byte_identical':True,'chinese_progress_readme_modified':False,'original_pdf_modified':False,'git_commit_made':False},'shared_source_hashes_unchanged':{p.relative_to(ROOT).as_posix():digest for p,digest in shared_hashes.items()},'limitations':'只核原书实际展示英文及格式，不外部改正原书人物职务或统计，也不添加原书没有的列头。'}
    write_new_or_identical(ROOT/'reports/volume15/2026-11-08_表4表5原图及英文技术复核.json',(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
if __name__=='__main__':main()
