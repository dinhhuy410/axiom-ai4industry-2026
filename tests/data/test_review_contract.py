import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
"""Validate optional-review serialization and geometric dependencies on synthetic data."""
import argparse,json
from copy import deepcopy
from pathlib import Path
from PIL import Image
from ocr_pipeline.storage import Store,read_json,canonical,sha,install_guard
from ocr_pipeline.contracts import word_ids,component
from ocr_pipeline.tables import extract_tables
from ocr_pipeline.specialized import extract_figures
from ocr_pipeline.fusion import fuse
from ocr_pipeline.review import apply_review
from ocr_pipeline.gate import gate
from test_pipeline import FakeBackend,empty_ocr

ROOT=Path(__file__).resolve().parent

def main(root):
    store=Store(root);store.root.mkdir(parents=True,exist_ok=True);config=__import__('configuration').load_config()[0];config['access_policy']['denied_images']=[str(ROOT/'reference_access_denied.png')];install_guard(store.root,config['access_policy'])
    image=store.path('synthetic.png');Image.new('RGB',(400,300),'white').save(image)
    page={'document_id':'review_contract','source_pdf':'synthetic.pdf','source_hash':'review_source','page_number':1,'source_image':str(image),
      'source_image_sha256':sha(image),'width':400,'height':300,'dpi':300,'config_hash':canonical(config)}
    words=word_ids(page,[{'text':'Điều kiện','bbox':[25,25,100,45],'confidence':99,'line':[1,1,1]},
      {'text':'Giá trị','bbox':[190,25,250,45],'confidence':99,'line':[1,1,1]},
      {'text':'x?','bbox':[25,110,80,135],'confidence':99,'line':[1,2,1]},
      {'text':'42Q','bbox':[190,110,250,135],'confidence':99,'line':[1,2,1]}])
    tables=extract_tables(page,words,[{'label':'table','score':.9,'bbox':[10,10,310,210]}],FakeBackend(),Store(store.path('table')),config,empty_ocr)
    comps={'layout':component('SUCCESS'),'tables':tables,'formulas':component('NOT_DETECTED'),'figures':component('NOT_DETECTED')}
    document=json.loads(json.dumps(fuse(page,words,deepcopy(words),comps,config)))
    checks={}
    def record_for(doc,block,after,name):
        b=block['bbox'];path=store.path(name)
        with Image.open(image) as source:source.crop(b).save(path)
        return {'document_id':doc['document_id'],'source_hash':doc['source_hash'],'config_hash':canonical(config),
          'automatic_snapshot_hash':canonical(doc),'content_id':block['block_id'],'before':block['selected_content'],'after':after,'reason':'Independent synthetic review dataflow',
          'evidence':{'image':str(path),'image_sha256':sha(path),'source_image_sha256':page['source_image_sha256'],'crop_bbox':b}}
    cell=next(b for b in document['pages'][0]['blocks'] if b['content_type']=='table_cell' and b['selected_content']=='42Q')
    record=record_for(document,cell,'42Ω','cell_review.png');changed,gated,audit=apply_review(document,[record],canonical(document),canonical(config))
    parent=next(b for b in changed['pages'][0]['blocks'] if b['block_id']==cell['parent_id']);matched=next(c for c in parent['structured_payload']['cells'] if c['unified_block_id']==cell['block_id'])
    checks['serialized_parent_cell_value_synchronized']=matched['text']=='42Ω'
    checks['native_word_projection_preserves_raw']=any(w['text']=='42Ω' for w in changed['pages'][0]['recognition_words']) and any(w['text']=='42Q' for w in changed['pages'][0]['raw_words'])
    reviewed=deepcopy(document)
    for b in reviewed['pages'][0]['blocks']:
        if b['content_type']=='table_cell' and b['structured_payload']['row']==1:b['verification_status']='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT'
    result=gate(reviewed);checks['unverified_headers_prevent_row_export']=not any(u['content_type']=='table_row' for u in result['trusted_export']['units'])
    for b in reviewed['pages'][0]['blocks']:
        if b['content_type']=='table_cell':b['verification_status']='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT'
    checks['fully_reviewed_synthetic_table_can_export_rows']=any(u['content_type']=='table_row' for u in gate(reviewed)['trusted_export']['units'])
    figures=extract_figures(page,words,[{'label':'image','score':.9,'bbox':[10,10,310,210]}],Store(store.path('figure')),empty_ocr)
    fdoc=fuse(page,words,words,{'layout':component('SUCCESS'),'tables':component('NOT_DETECTED'),'formulas':component('NOT_DETECTED'),'figures':figures},config)
    figure=next(b for b in fdoc['pages'][0]['blocks'] if b['content_type']=='figure');bad=record_for(fdoc,figure,'synthetic node','figure_review.png')
    bad['graph']={'coordinate_space':'source_300dpi_pixels_xyxy','nodes':[{'id':'outside','label':'outside','bbox':[350,250,390,290]}],'edges':[]}
    try:apply_review(fdoc,[bad],canonical(fdoc),canonical(config));checks['out_of_figure_graph_node_rejected']=False
    except ValueError:checks['out_of_figure_graph_node_rejected']=True
    bad=deepcopy(record);bad['after']=None
    try:apply_review(document,[bad],canonical(document),canonical(config));checks['undefined_review_text_rejected']=False
    except ValueError:checks['undefined_review_text_rejected']=True
    store.json('report.json',{'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'synthetic_data_only':True})
    print('Review contract checks',sum(checks.values()),'/',len(checks),[k for k,v in checks.items() if not v])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-root',required=True);main(p.parse_args().output_root)
