import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
"""Independent contract fixtures; no reference answers, models or historical OCR."""
from copy import deepcopy
import importlib,inspect,json,sys,traceback
from pathlib import Path
from PIL import Image
from ocr_pipeline.storage import Store,canonical,stable_id,sha,read_json,install_guard
from ocr_pipeline.contracts import component,word_ids,clip_box
from ocr_pipeline.specialized import extract_formulas,extract_figures,formula_regions,select_formula
from ocr_pipeline.tables import extract_tables,parse_structure
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.review import apply_review
from ocr_pipeline.runner import next_attempt,required_valid

ROOT=Path(__file__).resolve().parent

class FakeBackend:
    def __init__(self,fail=False,empty=False):self.fail=fail;self.empty=empty;self.calls=[]
    def call(self,kind,image,tag=''):
        self.calls.append((kind,tag))
        if self.fail:raise RuntimeError('Independent synthetic model failure')
        if kind=='formula':return {'payload':{'rec_formula':'' if self.empty else 'x=1'}}
        if kind=='table':
            with Image.open(image) as im:w,h=im.size
            html='<table><tr><td></td><td></td></tr><tr><td></td><td></td></tr></table>'
            boxes=[[0,0,w/2,h/2],[w/2,0,w,h/2],[0,h/2,w/2,h],[w/2,h/2,w,h]]
            measured=[{'bbox':b,'interior':[b[0]+3,b[1]+3,b[2]-3,b[3]-3],'blank_evidence':{'is_blank':False},'status':'SUCCESS'} for b in boxes]
            return {'payload':{'structure':[html],'bbox':boxes,'measured_geometry':{'cells':measured,'status':'SUCCESS'}}}
        return {'payload':{'boxes':[]}}

def empty_ocr(*args,**kwargs):return {'status':'EMPTY','words':[],'raw_text':''}

def main(output_root):
    config=__import__('configuration').load_config()[0];store=Store(output_root);store.root.mkdir(parents=True,exist_ok=True);config['access_policy']['denied_images']=[str(ROOT/'reference_access_denied.png')];install_guard(store.root,config['access_policy'])
    image=store.path('synthetic.png');Image.new('RGB',(800,600),'white').save(image)
    page={'document_id':'synthetic_document','source_pdf':'synthetic_unopened.pdf','source_hash':'synthetic_source',
      'page_number':999,'source_image':str(image),'source_image_sha256':sha(image),'width':800,'height':600,'dpi':300,'config_hash':canonical(config)}
    raw=word_ids(page,[{'text':'Điều','bbox':[30,30,90,55],'confidence':99,'line':[1,1,1]},
      {'text':'kiện','bbox':[100,30,145,55],'confidence':99,'line':[1,1,1]},
      {'text':'Giá trị','bbox':[190,30,260,55],'confidence':99,'line':[1,1,1]},
      {'text':'x?','bbox':[30,150,70,175],'confidence':99,'line':[1,2,1]},
      {'text':'42Ω','bbox':[190,150,250,175],'confidence':99,'line':[1,2,1]}])
    one=[{'label':'table','score':.9,'bbox':[10,10,310,210]}];multiple=one+[{'label':'table','score':.9,'bbox':[350,10,650,210]}]
    formula=[{'label':'formula','score':.9,'bbox':[10,250,300,310]}];figure=[{'label':'image','score':.9,'bbox':[350,250,700,550]}]
    checks=[]
    def check(name,fn):
        try:fn();checks.append({'name':name,'status':'PASS'})
        except Exception as error:checks.append({'name':name,'status':'FAIL','error':str(error),'traceback':traceback.format_exc(limit=4)})
    def assert_true(value,message='Assertion failed'):
        if not value:raise AssertionError(message)
    def components(t=None,f=None,g=None,layout_status='SUCCESS'):
        return {'layout':component(layout_status,one+formula+figure),'tables':t or component('NOT_DETECTED'),
          'formulas':f or component('NOT_DETECTED'),'figures':g or component('NOT_DETECTED')}
    def table_case():
        tables=extract_tables(page,raw,one,FakeBackend(),Store(store.path('new_table')),config,empty_ocr)
        doc=fuse(page,raw,deepcopy(raw),components(t=tables),config)
        assert_true(len([b for b in doc['pages'][0]['blocks'] if b['content_type']=='table'])==1)
        assert_true(tables['items'][0]['rows']==2 and tables['items'][0]['columns']==2)
        assert_true(tables['items'][0]['cells'][3]['text']=='42Ω')
        assert_true(all(b['page_number']==999 for b in doc['pages'][0]['blocks']))
    check('preflight_new_table_outside_development_page',table_case)
    def formula_case():
        formulas=extract_formulas(page,raw,formula,FakeBackend(),Store(store.path('fresh_formula')),config)
        doc=fuse(page,raw,raw,components(f=formulas),config)
        block=next(b for b in doc['pages'][0]['blocks'] if b['content_type']=='formula')
        assert_true(block['selected_content']=='x=1' and block['verification_status']=='UNRESOLVED')
        assert_true(not gate(doc)['trusted_export']['units'] or all(u['content_type']!='formula' for u in gate(doc)['trusted_export']['units']))
    check('preflight_formula_without_review_record',formula_case)
    def figure_case():
        figures=extract_figures(page,raw,figure,Store(store.path('fresh_figure')),empty_ocr)
        doc=fuse(page,raw,raw,components(g=figures),config);b=next(b for b in doc['pages'][0]['blocks'] if b['content_type']=='figure')
        assert_true(b['structured_payload']['graph']['edges']==[] and b['parent_id'] is None)
        assert_true(b['source_references'][0]['sha256']==page['source_image_sha256'])
    check('preflight_figure_without_review_record',figure_case)
    check('preflight_formula_without_history',lambda:assert_true(select_formula([{'raw_latex':'x=1'}])['selected']['raw_latex']=='x=1'))
    check('preflight_plain_text_positive_control',lambda:assert_true(fuse(page,raw,raw,components(),config)['raw_word_count']==5))
    check('preflight_existing_formula_positive_control',lambda:assert_true(select_formula([{'raw_latex':'x=1'},{'raw_latex':'y=2'}])['selected']['raw_latex']=='x=1'))
    def multiple_tables():
        tables=extract_tables(page,raw,multiple,FakeBackend(),Store(store.path('multiple_tables')),config,empty_ocr);doc=fuse(page,raw,raw,components(t=tables),config)
        parents=[b for b in doc['pages'][0]['blocks'] if b['content_type']=='table'];cells=[b for b in doc['pages'][0]['blocks'] if b['content_type']=='table_cell']
        assert_true(len(parents)==2 and len(cells)==8 and len({b['block_id'] for b in cells})==8)
        assert_true(all(c['parent_id'] in {b['block_id'] for b in parents} for c in cells))
    check('multiple_tables_and_missing_cell_OCR',multiple_tables)
    check('empty_specialized_lists',lambda:assert_true(len(fuse(page,raw,raw,components(),config)['pages'][0]['blocks'])==2))
    check('empty_formula_selector_explicit',lambda:assert_true(select_formula([])=={'status':'EMPTY','selected':None,'reason':'No nonempty formula candidate; source image retained'}))
    def failure_case():
        formulas=extract_formulas(page,raw,formula,FakeBackend(fail=True),Store(store.path('model_failure')),config)
        assert_true(formulas['status']=='FAILED' and formulas['items'][0]['status']=='FAILED')
        assert_true(Path(formulas['items'][0]['evidence']['image']).is_file() and formulas['errors'])
        assert_true(not any(u['content_type']=='formula' for u in gate(fuse(page,raw,raw,components(f=formulas),config))['trusted_export']['units']))
    check('model_failure_preserves_crop_and_blocks_index',failure_case)
    def missing_layout():
        doc=fuse(page,raw,raw,components(layout_status='FAILED'),config);result=gate(doc)
        assert_true(result['coverage']['accepted_export_word_count']==0 and result['review_queue']['items'])
    check('missing_layout_not_silent_success',missing_layout)
    doc=fuse(page,raw,raw,components(),config)
    check('empty_review_is_optional',lambda:assert_true(apply_review(doc,[],canonical(doc),canonical(config))[0]==doc))
    def wrong_review():
        record={'document_id':doc['document_id'],'source_hash':'wrong','config_hash':canonical(config),'automatic_snapshot_hash':canonical(doc),
          'content_id':doc['pages'][0]['blocks'][0]['block_id'],'before':'','after':'fabricated','evidence':{},'reason':'synthetic mismatch'}
        try:apply_review(doc,[record],canonical(doc),canonical(config))
        except ValueError:return
        raise AssertionError('Wrong-source review was accepted')
    check('wrong_source_review_rejected',wrong_review)
    def condition_group():
        tables=extract_tables(page,raw,one,FakeBackend(),Store(store.path('condition_group')),config,empty_ocr)
        doc=fuse(page,raw,raw,components(t=tables),config);result=gate(doc)
        assert_true(result['dependencies'] and any(d['dependency_status']=='UNRESOLVED' for d in result['dependencies']))
        assert_true(not any(u['content_type']=='table_row' for u in result['trusted_export']['units']))
    check('unresolved_condition_never_exports_value',condition_group)
    def deterministic():
        other=fuse(page,raw,raw,components(),config);assert_true(canonical(doc)==canonical(other));assert_true(canonical(gate(doc))==canonical(gate(other)))
        assert_true(all(b['source_references'][0]['sha256']==page['source_image_sha256'] for b in doc['pages'][0]['blocks']))
    check('deterministic_stable_IDs_and_provenance',deterministic)
    def no_words():
        empty=fuse(page,[],[],components(),config);result=gate(empty)
        assert_true(result['coverage']['native_word_denominator']==0 and result['coverage']['accepted_export_fraction'] is None)
    check('empty_OCR_does_not_become_perfect_coverage',no_words)
    check('invalid_crop_is_explicit',lambda:assert_true(clip_box([30,20,10,5],800,600) is None))
    check('merged_native_spans_preserved',lambda:assert_true(parse_structure({'structure':['<table><tr><td colspan="2"></td></tr></table>']})[0][0]['colspan']==2))
    def import_safety():
        before=store.files()
        for name in ['ocr_pipeline.storage','ocr_pipeline.contracts','ocr_pipeline.backend','ocr_pipeline.native_worker','ocr_pipeline.tables','ocr_pipeline.specialized','ocr_pipeline.review','ocr_pipeline.runner']:importlib.import_module(name)
        assert_true(before==store.files())
    check('imports_have_no_artifact_side_effects',import_safety)
    def resume():
        attempt,resumed=next_attempt(store,999,'synthetic_identity');assert_true(not resumed);s=Store(attempt);s.json('page_input.json',page);s.text('payload.txt','source evidence')
        record={'identity':'synthetic_identity','status':'COMPLETE_WITH_UNRESOLVED','files':s.files()};s.json('completion.json',record)
        second,resumed=next_attempt(store,999,'synthetic_identity');assert_true(not resumed and second!=attempt)
        assert_true(not required_valid(attempt,'synthetic_identity'))
    check('resume_rejects_incomplete_artifact_set',resume)
    store.json('report.json',{'status':'PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL','checks':checks,
      'pass_count':sum(c['status']=='PASS' for c in checks),'total':len(checks),'real_model_inference':False,'references_read':False})
    print('Fixtures',sum(c['status']=='PASS' for c in checks),'/',len(checks),[(c['name'],c.get('error')) for c in checks if c['status']!='PASS'])

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--output-root',required=True);main(parser.parse_args().output_root)
