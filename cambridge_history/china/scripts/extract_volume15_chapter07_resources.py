"""Save the three chapter7 tables as source-bit-preserving technical resources."""
from io import BytesIO
from pathlib import Path
import copy
import json
import re
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode
from extract_volume15_maps23 import sha, write_new_or_identical

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / '15 中华人民共和国下册（英文原书·缺第1章）.pdf'
SOURCE_SHA = '786f8b295c7c1984d8ab08e90ab83e1bb69dec938c70464731e5537bfbb26b53'
SPECS = [(29,500,(180,290,1620,2080),'table-29-tight-preview.png'),(30,503,(180,280,1620,1740),'table-30-tight-preview.png'),(31,504,(150,280,1660,1290),'table-31-crop-preview.png')]
def read(p):
    return json.loads((ROOT/p).read_text(encoding='utf-8'))
def save(p, x):
    write_new_or_identical(ROOT/p,(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def png(im):
    b=BytesIO();im.save(b,format='PNG');return b.getvalue()
def main():
    assert sha(SOURCE.read_bytes()) == SOURCE_SHA
    shared = [ROOT/'data/volume15/volume15-pages.json',ROOT/'data/volume15/volume15-extraction-corrections.json',ROOT/'第十五卷/15 中华人民共和国下册（英文提取底稿·缺第1章及索引）.md',ROOT/'data/volume15/extraction-manifest.json']
    before = {p:sha(p.read_bytes()) for p in shared}
    early_path = 'data/volume15/chapter07-tables29-30-english-candidates.json'
    late_path = 'data/volume15/chapter07-table31-english-candidate.json'
    independent_path = 'tmp/volume15/chapter07-table31-and-literals-independent-followup.json'
    history = {p:sha((ROOT/p).read_bytes()) for p in [early_path,late_path,independent_path]}
    assert history[independent_path] == '82bef5f2f8601d6c506cd20a33d2b071b8530e012ad1e458739a75cf6ff2e86e'
    entries = {t['table_number']:t for t in read(early_path)['tables']}
    entries[31] = read(late_path)
    reader = PdfReader(SOURCE)
    records=[]
    adopted=[]
    for n,p,box,preview in SPECS:
        page = reader.pages[p-1]
        obj = page['/Resources']['/XObject']['/Im0'].get_object()
        assert obj['/Filter']=='/CCITTFaxDecode' and obj['/BitsPerComponent']==1
        assert obj['/ColorSpace']=='/DeviceGray' and '/Decode' not in obj
        w,h = int(obj['/Width']),int(obj['/Height'])
        stream = obj._data
        tiff = CCITTFaxDecode.decode(stream,obj['/DecodeParms'],h)
        with Image.open(BytesIO(tiff)) as im:
            im.load()
            assert im.mode=='1' and im.size==(w,h)
            assert b''.join(tiff[o:o+c] for o,c in zip(im.tag_v2[273],im.tag_v2[279]))==stream
            assert int(im.tag_v2[259])==4
            crop = im.crop(box)
            cropped = png(crop)
            assert (ROOT/'tmp/volume15/chapter07-native'/preview).read_bytes()==cropped
            with Image.open(BytesIO(cropped)) as check:
                check.load();assert check.mode==im.mode and check.size==crop.size and check.tobytes()==crop.tobytes()
            pixel_sha = sha(crop.tobytes())
        tp=f'第十五卷/assets/table-{n:02d}-source-page-p{p}.tiff'
        pp=f'第十五卷/assets/table-{n:02d}-source-p{p}.png'
        write_new_or_identical(ROOT/tp,tiff)
        write_new_or_identical(ROOT/pp,cropped)
        record={'table_number':n,'source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'source_pdf_page':p,'printed_page':p+78,'xobject_resource':'/Im0','xobject_filter':'/CCITTFaxDecode','bits_per_component':1,'pixel_dimensions':[w,h],'pdf_rotate':int(page.get('/Rotate',0)),'original_xobject_stream_sha256':sha(stream),'original_xobject_stream_bytes':len(stream),'original_stream_preserved':True,'tiff_strip_bytes_equal_original_stream':True,'full_original_page_asset':tp,'full_asset_sha256':sha(tiff),'cropped_table_asset':pp,'cropped_table_asset_sha256':sha(cropped),'crop_box_native_pixels':list(box),'crop_dimensions':[box[2]-box[0],box[3]-box[1]],'crop_pixels_sha256':pixel_sha,'resampled':False,'crop_png_lossless_roundtrip_verified':True,'crop_equal_actually_viewed_preview_bytes':True,'english_transcription':f'data/volume15/chapter07-table{n:02d}-english.json','scope':'完整表号、表题、分组表头、表体及全表注/来源，裁片不重采样；整页TIFF保留原始CCITT图像流。'}
        save(f'data/volume15/table-{n:02d}-source.json',record)
        item = copy.deepcopy(entries[n])
        item.pop('applied',None)
        if 'title' in item:
            item['caption']=item['title']
        item.update({'status':'原图核定的英文表格技术资源，不含中文译文。','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'source_assets':record,'historical_candidate_file':early_path if n<31 else late_path,'historical_candidate_sha256':history[early_path if n<31 else late_path],'text_correction_layer_status':'本次资源操作不应用任何新候选，不改共有英文提取层。'})
        if n==31:
            item['independent_numeric_review']={'path':independent_path,'sha256':history[independent_path],'fields_checked':72,'result':'12×6展示字段及表头/来源一致；1980professional students1,243,000已原图二读。'}
        save(f'data/volume15/chapter07-table{n:02d}-english.json',item)
        records.append(record);adopted.append(item)
    contact = ROOT/'tmp/volume15/chapter07-native/tables29-31-asset-contact.jpg'
    if not contact.exists():
        sheet=Image.new('RGB',(1830,1310),'#e8ebed');draw=ImageDraw.Draw(sheet)
        font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',23)
        for i,row in enumerate(records):
            x=20+i*600
            draw.text((x,16),f"Table{row['table_number']} | p.{row['source_pdf_page']}",font=font,fill='#1e3240')
            with Image.open(ROOT/row['cropped_table_asset']) as im:
                im.thumbnail((570,1230));sheet.paste(im.convert('RGB'),(x,60))
        sheet.save(contact,quality=95)
    assert before=={p:sha(p.read_bytes()) for p in shared}
    assert history=={p:sha((ROOT/p).read_bytes()) for p in history}
    assert sha(SOURCE.read_bytes())==SOURCE_SHA
    report={'date':'2026-11-08','source_file':SOURCE.name,'source_sha256':SOURCE_SHA,'scope':'第7章表29/30/31正式原像素和完整英文技术资源；没有地图/其他插图。','tables':records,'table_count':3,'main_year_rows':38,'display_rows_including_subrows':50,'table29_note_a_cell_calls':adopted[0]['cell_note_markers'],'table30_student_subdivision_groups':4,'table31_display_fields':72,'source_cautions':['表29原注a明确解释1965数字与另一资料不一致，表中1,681,900/84.7及注中682,000/70分别保留。','表30 Sources明确说明1976/1979学校数与他书不同，原数192,152/144,233照保留。','表31保持1980/1981四个职业/农业子行及1982学校数原空白；不据差额推填。'],'historical_candidates_byte_identical':history,'shared_source_four_files_byte_identical':{p.relative_to(ROOT).as_posix():h for p,h in before.items()},'source_original_unchanged':True,'all_original_streams_byte_preserved':True,'all_crops_native_pixels_lossless':True,'actually_viewed_native_previews':[{'path':f'tmp/volume15/chapter07-native/{preview}','sha256':sha((ROOT/f'tmp/volume15/chapter07-native/{preview}').read_bytes())} for n,p,box,preview in SPECS],'contact_generated_not_yet_claimed_viewed':{'path':contact.relative_to(ROOT).as_posix(),'sha256':sha(contact.read_bytes())},'chinese_progress_readme_written':False,'new_source_corrections_applied':False,'git_commit_made':False,'limits':'原图保存和英文转录是技术准备，不是中文翻译、原书统计事实核查或全章逐句语义精校。'}
    save('reports/volume15/2026-11-08_第7章表29-31原像素及英文资源.json',report)
    print(json.dumps({'tables':3,'main_year_rows':38,'display_rows':50,'source_and_shared_unchanged':True,'report':'reports/volume15/2026-11-08_第7章表29-31原像素及英文资源.json'},ensure_ascii=False))
if __name__=='__main__':
    main()
