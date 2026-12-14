"""Public CLI with explicit document-level failure records and immutable outputs."""
import argparse
from pathlib import Path
from ocr_pipeline.runner import execute
from ocr_pipeline.storage import Store

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-pdf',required=True);p.add_argument('--pages',nargs='+',type=int,required=True)
    p.add_argument('--output-root',required=True);p.add_argument('--config',required=True);p.add_argument('--images');a=p.parse_args()
    try:
        result=execute(a.source_pdf,a.pages,a.output_root,a.config,a.images)
        print('Processed',result['processed_page_count'],'complete',result['all_required_outputs_present'])
        if not result['all_required_outputs_present']:raise SystemExit(2)
    except Exception as failure:
        store=Store(a.output_root);index=0
        while store.path(f'document_error-{index:03d}.json').exists():index+=1
        store.json(f'document_error-{index:03d}.json',{'status':'FAILED','level':'document','error':type(failure).__name__+': '+str(failure),
          'source_pdf':str(Path(a.source_pdf).resolve()),'index_export_permitted':False,'required_outputs_complete':False})
        raise

if __name__=='__main__':main()
