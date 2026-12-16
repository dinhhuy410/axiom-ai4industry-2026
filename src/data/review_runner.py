"""Apply optional source-only review to an already sealed automatic page snapshot."""
import argparse,sys,time
from pathlib import Path
from ocr_pipeline.storage import Store,read_json,sha,canonical,install_guard
from ocr_pipeline.review import apply_review

def main(snapshot,lock_path,config_path,records_path,output_root):
    config=read_json(config_path);store=Store(output_root);store.root.mkdir(parents=True,exist_ok=True);install_guard(store.root,config['access_policy']);start=time.perf_counter()
    try:
        lock_path=Path(lock_path).resolve();lock=read_json(lock_path);snapshot=Path(snapshot).resolve();relative=str(snapshot.relative_to(lock_path.parent))
        if relative not in lock['files'] or sha(snapshot)!=lock['files'][relative]:raise ValueError('Automatic page snapshot is not covered by its prediction seal')
        if lock['config_hash']!=canonical(config):raise ValueError('Review config differs from the automatic snapshot')
        doc=read_json(snapshot);records=read_json(records_path)
        if isinstance(records,dict):records=records['records']
        reviewed,gated,audit=apply_review(doc,records,sha(snapshot),canonical(config))
        store.json('source_reviewed_before_gate.json',reviewed);store.json('source_reviewed_after_gate.json',gated)
        store.json('trusted_export_candidate.json',gated['trusted_export']);store.json('unresolved_content.json',gated['unresolved_content']);store.json('correction_audit.json',audit)
        store.json('review_manifest.json',{'status':'SUCCESS','review_records':len(records),'corrections_applied':len(audit),
          'automatic_snapshot_sha256':sha(snapshot),'source_hash':doc['source_hash'],'config_hash':canonical(config),'seconds':time.perf_counter()-start,
          'human_verified':0,'ground_truth_input':False})
        store.json('review_prediction_lock.json',{'files':store.files(),'evaluation_started':False})
        print('Optional review complete',len(records),'records')
    except Exception as failure:
        store.json('review_error.json',{'status':'FAILED','error':type(failure).__name__+': '+str(failure),'index_export_permitted':False})
        raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--snapshot',required=True);p.add_argument('--lock-file',required=True);p.add_argument('--config',required=True)
    p.add_argument('--records',required=True);p.add_argument('--output-root',required=True);a=p.parse_args();main(a.snapshot,a.lock_file,a.config,a.records,a.output_root)
