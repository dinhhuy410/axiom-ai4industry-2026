import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
"""Isolate a real PDF render/OCR fixture from its test harness write scope."""
import argparse
from pathlib import Path
from ocr_pipeline.storage import Store,read_json,sha
from ocr_pipeline.runner import execute

class EmptyLayoutBackend:
    def __init__(self,*args):self.records=[]
    def call(self,*args):return {'payload':{'boxes':[]}}
    def close(self,**kwargs):pass

def main(source,config,root):
    from unittest.mock import patch
    from types import SimpleNamespace
    with patch('ocr_pipeline.text.psutil.virtual_memory',return_value=SimpleNamespace(available=0)):
        interrupted=execute(source,[1],root,config,backend_factory=EmptyLayoutBackend)
    partial_unsealed=not interrupted['all_required_outputs_present'] and not (Path(root)/'automatic_prediction_lock.json').exists()
    first=execute(source,[1],root,config,backend_factory=EmptyLayoutBackend)
    item=first['results'][0];attempt=Path(item['artifact_directory']);words=read_json(attempt/'automatic_before_gate.json')['raw_word_count']
    digest=sha(attempt/'automatic_before_gate.json');second=execute(source,[1],root,config,backend_factory=EmptyLayoutBackend)
    checks={'transient_RAM_failure_left_no_prediction_seal':partial_unsealed,'complete':first['all_required_outputs_present'],'has_native_words':words>=2,
      'fresh_PDF_render':read_json(attempt/'timings.json')['render_status']=='FRESH_RENDER',
      'resume_skipped_inference':second['resumed_pages']==[1],'sealed_prediction_unchanged':sha(attempt/'automatic_before_gate.json')==digest}
    Store(root).json('render_control_result.json',{'checks':checks,'all_pass':all(checks.values())})
    if not all(checks.values()):raise RuntimeError('Actual render/resume fixture failed')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-pdf',required=True);p.add_argument('--config',required=True);p.add_argument('--output-root',required=True)
    a=p.parse_args();main(a.source_pdf,a.config,a.output_root)
