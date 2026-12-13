"""Build an optional risk-based and seeded random review plan from sealed snapshots."""
import argparse,random,re
from pathlib import Path
from ocr_pipeline.storage import Store,read_json,sha,canonical,install_guard

def plan(documents,gated,seed,sample_size):
    active=[item for result in gated for item in result['review_queue']['items']]
    technical=[];candidates=[]
    for doc in documents:
        for page in doc['pages']:
            for block in page['blocks']:
                if block['content_type']!='text':continue
                risks=[page['word_risks'][i] for i in block['source_word_ids']]
                base={'page':page['page_number'],'block_id':block['block_id'],'bbox':block['bbox'],'source_word_ids':block['source_word_ids'],
                  'source_image':page['source_image'],'source_image_sha256':page['source_image_sha256'],'selected_content':block['selected_content'],'verification_status':'UNVERIFIED'}
                if any(r['severity']=='P2' for r in risks) and re.search(r'[A-Z]{2,}|[Ωµμ≤≥]|[A-Za-z]\d|\d[A-Za-z]',block['selected_content'] or ''):
                    technical.append(base|{'severity':'P2','selection_reason':'technical_signal_audit'})
                if len(block['source_word_ids'])>=4 and all(not r['severity'] for r in risks):candidates.append(base)
    sampled=random.Random(seed).sample(candidates,min(sample_size,len(candidates)))
    return {'active_risks':active,'technical_P2_audit':technical,'random_unflagged':[x|{'selection_reason':'seeded_random_unflagged'} for x in sampled],
      'seed':seed,'random_sample_size':len(sampled),'scope':'Review selection only; no corrections or claims that unflagged content is correct','references_used':False}

def main(run_root,destination):
    root=Path(run_root).resolve();config=read_json(root/'resolved_config.json');out=Path(destination).resolve();install_guard(out.parent,config['access_policy'])
    manifest=read_json(sorted(root.glob('processing_manifest-*.json'))[-1]);lock=read_json(root/manifest['prediction_lock_file'])
    if any(sha(root/p)!=h for p,h in lock['files'].items()):raise ValueError('Automatic prediction seal mismatch')
    documents=[];gated=[]
    for item in manifest['results']:
        attempt=Path(item['artifact_directory']);documents.append(read_json(attempt/'automatic_before_gate.json'));gated.append(read_json(attempt/'automatic_after_gate.json'))
    result=plan(documents,gated,config['review_seed'],config['random_audit_size'])
    result['deterministic_repeat_pass']=canonical(result)==canonical(plan(documents,gated,config['review_seed'],config['random_audit_size']))
    Store(out.parent).json(out.name,result)
    print('Optional review plan',len(result['active_risks']),'active,',len(result['technical_P2_audit']),'technical audit,',result['random_sample_size'],'random')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-root',required=True);p.add_argument('--destination',required=True);a=p.parse_args();main(a.run_root,a.destination)
