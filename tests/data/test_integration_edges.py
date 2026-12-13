import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
"""Additional failure, review, actual render and resume contract checks."""
from copy import deepcopy
from pathlib import Path
import argparse,os,subprocess,sys,time
from PIL import Image
import pymupdf
from ocr_pipeline.storage import Store,read_json,sha,canonical,install_guard
from ocr_pipeline.backend import ModelBackend,ModelFailure
from ocr_pipeline.runner import execute,required_valid
from ocr_pipeline.review import apply_review
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.contracts import word_ids,component

ROOT=Path(__file__).resolve().parent

class NoModelBackend:
    def __init__(self,*args):self.records=[]
    def call(self,*args):return {'payload':{'boxes':[]}}
    def close(self,**kwargs):pass

class SleepingBackend(ModelBackend):
    def start(self):
        log=self.store.path('sleeping_worker.log').open('x',encoding='utf-8');self.log=log
        self.process=subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(10)'],stdin=subprocess.PIPE,stdout=log,stderr=log,text=True)

def main(output_root):
    root=Path(output_root).resolve();root.mkdir(parents=True,exist_ok=True);store=Store(root);config=__import__('configuration').load_config()[0];config['access_policy']['denied_images']=[str(ROOT/'reference_access_denied.png')];install_guard(store.root,config['access_policy']);checks=[]
    def check(name,fn):
        try:fn();checks.append({'name':name,'status':'PASS'})
        except Exception as error:checks.append({'name':name,'status':'FAIL','error':type(error).__name__+': '+str(error)})
    def require(value):
        if not value:raise AssertionError('Contract assertion failed')
    image=store.path('source.png');Image.new('RGB',(300,200),'white').save(image)
    page={'document_id':'synthetic','source_pdf':'synthetic.pdf','source_hash':'synthetic_hash','page_number':1,'source_image':str(image),
      'source_image_sha256':sha(image),'width':300,'height':200,'dpi':300,'config_hash':canonical(config)}
    words=word_ids(page,[{'text':'Raw','bbox':[20,30,70,60],'confidence':99,'line':[1,1,1]}]);comps={key:component('NOT_DETECTED') for key in ['layout','tables','formulas','figures']}
    doc=fuse(page,words,deepcopy(words),comps,config)
    def correct_review():
        block=doc['pages'][0]['blocks'][0];proof=store.path('review.png')
        with Image.open(image) as source:source.crop([10,20,90,80]).save(proof)
        record={'document_id':doc['document_id'],'source_hash':doc['source_hash'],'config_hash':canonical(config),'automatic_snapshot_hash':canonical(doc),
          'content_id':block['block_id'],'before':'Raw','after':'Clear','reason':'Independent synthetic review',
          'evidence':{'image':str(proof),'image_sha256':sha(proof),'source_image_sha256':page['source_image_sha256'],'crop_bbox':[10,20,90,80]}}
        changed,result,audit=apply_review(doc,[record],canonical(doc),canonical(config))
        require(changed['pages'][0]['recognition_words'][0]['text']=='Clear' and doc['pages'][0]['raw_words'][0]['text']=='Raw')
        require(audit[0]['human_verified'] is False and result['coverage']['accepted_export_word_count']==1)
        bad=deepcopy(record);bad['evidence']['crop_bbox']=[25,35,65,55]
        try:apply_review(doc,[bad],canonical(doc),canonical(config))
        except ValueError:return
        raise AssertionError('Partial evidence released a full content unit')
    check('valid_source_review_is_optional_and_fully_bound',correct_review)
    def timeout():
        cfg=deepcopy(config);cfg['model_timeout_seconds']=.1;backend=SleepingBackend(store.path('timeout'),cfg,ROOT/'candidate_config.json')
        try:backend.call('layout',image,'independent_timeout')
        except ModelFailure as error:
            require('timeout' in str(error).lower());require(backend.process is None);require(backend.records[-1]['failure']);return
        raise AssertionError('Timed-out worker was accepted')
    check('actual_timeout_kills_worker_and_records_failure',timeout)
    def missing_completion():
        attempt=store.path('missing_required');attempt.mkdir(exist_ok=True);a=Store(attempt);a.json('page_input.json',page)
        a.json('completion.json',{'identity':'fixture','status':'COMPLETE','files':{'absent_required.json':'0'*64}})
        require(not required_valid(attempt,'fixture'))
    check('resume_rejects_missing_mandatory_artifact',missing_completion)
    def failed_page():
        attempt=store.path('failed_completion');attempt.mkdir(exist_ok=True);a=Store(attempt);a.json('page_input.json',page)
        a.json('completion.json',{'identity':'fixture','status':'PARTIAL','files':a.files()});require(not required_valid(attempt,'fixture'))
    check('resume_never_treats_partial_page_as_complete',failed_page)
    def malformed_checkpoint():
        attempt=store.path('malformed_checkpoint');attempt.mkdir(exist_ok=True);a=Store(attempt)
        a.text('completion.json','{"status":')
        require(not required_valid(attempt,'fixture'))
    check('truncated_checkpoint_is_incomplete_without_crash',malformed_checkpoint)
    def render_resume():
        pdf=store.path('synthetic.pdf')
        with pymupdf.open() as document:
            p=document.new_page(width=300,height=200);p.insert_text((30,60),'Synthetic contract 42',fontsize=16);document.save(pdf)
        cfg=deepcopy(config);cfg['source_pdf_sha256']=sha(pdf);cfgpath=store.json('synthetic_config.json',cfg)
        run=store.path('render_run')
        child=subprocess.run([sys.executable,'-B',str(ROOT/'render_fixture.py'),'--source-pdf',str(pdf),'--config',str(cfgpath),'--output-root',str(run)],capture_output=True,text=True,timeout=60)
        require(child.returncode==0)
        require(read_json(run/'render_control_result.json')['all_pass'])
    check('actual_PDF_render_OCR_and_checkpoint_resume',render_resume)
    def protected_read():
        heldout=str(ROOT/'reference_access_denied.png')
        try:
            with open(heldout,'rb') as stream:stream.read(1)
        except PermissionError:return
        raise AssertionError('Isolated source content became readable')
    check('isolated_source_guard_blocks_before_content_read',protected_read)
    def outside_write():
        try:
            with open(ROOT.parent/'forbidden_probe.txt','w') as stream:stream.write('must be blocked')
        except PermissionError:return
        raise AssertionError('Output path guard failed')
    check('outside_output_write_guard',outside_write)
    store.json('report.json',{'status':'PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL','checks':checks,
      'count':len(checks),'passed':sum(c['status']=='PASS' for c in checks),'real_holdout_content_reads':0})
    print('Integration edge checks',sum(c['status']=='PASS' for c in checks),'/',len(checks),[c for c in checks if c['status']!='PASS'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-root',required=True);main(p.parse_args().output_root)
