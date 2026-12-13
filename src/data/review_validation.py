"""Source-bound reviewed orchestration over immutable production predictions."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
from ocr_pipeline.storage import Store,read_json,sha,canonical,install_guard
from ocr_pipeline.eligibility import validate_export
from ocr_pipeline.review import apply_review
from ocr_pipeline.geometry import union,center_inside
from ocr_pipeline.metrics import px
from production_metrics import score_views
from validation import verify_candidate,verify_predictions,verify_files,run_manifest,save,regression_valid,MODULE_ROOT

def automatic_pages(root):
    candidate=verify_candidate(root);seal=verify_predictions(root);config=read_json(root/'candidate/resolved_config.json')
    pages={}
    for item in run_manifest(root)['results']:
        folder=Path(item['artifact_directory']).resolve();snapshot=folder/'automatic_before_gate.json'
        if not folder.is_relative_to((root/'run').resolve()) or seal['files'].get(str(snapshot))!=sha(snapshot):raise ValueError('Snapshot outside sealed production run')
        document=read_json(snapshot);page=document['pages'][0]
        if (document['source_hash']!=candidate['source_pdf_sha256'] or page['source_hash']!=document['source_hash'] or
            page['config_hash']!=canonical(config) or page['page_number']!=item['page_number'] or
            seal['files'].get(page['source_image'])!=page['source_image_sha256'] or sha(page['source_image'])!=page['source_image_sha256']):
            raise ValueError('Stale/mismatched source, configuration, page or snapshot')
        pages[item['page_number']]={'snapshot':snapshot,'document':document,'gate':read_json(folder/'automatic_after_gate.json')}
    return candidate,seal,config,pages

def make_lock(root):
    candidate,seal,config,pages=automatic_pages(root)
    files={str(Path(p).resolve().relative_to(root)):h for p,h in seal['files'].items()}
    lock={'files':files,'config_hash':canonical(config),'candidate_sha256':sha(root/'candidate/manifest.json'),
        'production_prediction_seal_sha256':sha(root/'prediction_seal.json'),'source_hash':candidate['source_pdf_sha256']}
    save(root/'review_lock.json',lock)
    save(root/'source_review_checkpoint.json',{'status':'STOP_FOR_SOURCE_IMAGE_INSPECTION','human_verified':0,
        'candidate_sha256':lock['candidate_sha256'],'snapshots':[{'page':n,'path':str(v['snapshot']),'sha256':sha(v['snapshot']),
            'source_image':v['document']['pages'][0]['source_image']} for n,v in pages.items()],
        'requirements':['Inspect fresh source images and complete block scopes','Check whether each error still exists',
            'Create new source/config/snapshot/evidence-bound records; do not rehash historical records',
            'Use explicit source_alignment for token split/merge; do not supply invented bounding boxes']})
    print('STOP: inspect fresh source images and prepare new evidence-bound records')

def checked_lock(root):
    candidate,seal,config,pages=automatic_pages(root);lock=read_json(root/'review_lock.json')
    expected={str(Path(p).resolve().relative_to(root)):h for p,h in seal['files'].items()}
    if (lock['files']!=expected or lock['config_hash']!=canonical(config) or lock['source_hash']!=candidate['source_pdf_sha256'] or
        lock['candidate_sha256']!=sha(root/'candidate/manifest.json') or lock['production_prediction_seal_sha256']!=sha(root/'prediction_seal.json')):
        raise ValueError('Stale production review lock')
    return candidate,seal,config,pages

def apply(root,review_root,records_path):
    candidate,seal,config,pages=checked_lock(root)
    if review_root.exists():raise FileExistsError('Preserve reviewed history; choose a fresh review output')
    records=read_json(records_path);records=records['records'] if isinstance(records,dict) else records
    if not records:raise ValueError('Source-reviewed output requires explicit new records')
    grouped={n:[] for n in pages};seen=set();inputs={str(records_path):sha(records_path)}
    for record in records:
        n=record['page']
        if n not in grouped:raise ValueError('Review outside frozen Development selection')
        key=(n,record['content_id'])
        if key in seen:raise ValueError('Duplicate/conflicting correction target')
        seen.add(key);grouped[n].append(record)
        evidence=record['evidence'];inputs[evidence['image']]=sha(evidence['image'])
    prepared=[]
    for n,item in pages.items():
        document,gated,audit=apply_review(item['document'],grouped[n],sha(item['snapshot']),canonical(config)) if grouped[n] else (deepcopy(item['document']),deepcopy(item['gate']),[])
        validate_export(gated);prepared.append((n,document,gated,audit))
    review_root.mkdir(parents=True);store=Store(review_root)
    for n,document,gated,audit in prepared:
        prefix=f'pages/page-{n:04d}/'
        store.json(prefix+'source_reviewed_before_gate.json',document);store.json(prefix+'source_reviewed_after_gate.json',gated)
        store.json(prefix+'trusted_export_candidate.json',gated['trusted_export']);store.json(prefix+'correction_audit.json',audit)
    store.json('review_manifest.json',{'candidate_sha256':sha(root/'candidate/manifest.json'),'automatic_seal_sha256':sha(root/'prediction_seal.json'),
        'config_hash':canonical(config),'source_hash':candidate['source_pdf_sha256'],'review_records':len(records),
        'pages':list(pages),'human_verified':0,'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT',
        'automatic_snapshots':{str(v['snapshot']):sha(v['snapshot']) for v in pages.values()}})
    store.json('review_prediction_seal.json',{'files':store.files(),'inputs':inputs,'candidate_sha256':sha(root/'candidate/manifest.json'),
        'automatic_seal_sha256':sha(root/'prediction_seal.json')})
    print('Applied evidence-bound review into a separate sealed output')

def verify_review(root,review_root):
    automatic_pages(root);seal=read_json(review_root/'review_prediction_seal.json')
    if seal['candidate_sha256']!=sha(root/'candidate/manifest.json') or seal['automatic_seal_sha256']!=sha(root/'prediction_seal.json'):raise ValueError('Reviewed/automatic candidate mismatch')
    paths={}
    for relative,digest in seal['files'].items():
        path=(review_root/relative).resolve()
        if not path.is_relative_to(review_root.resolve()):raise ValueError('Reviewed seal path escape')
        paths[str(path)]=digest
    verify_files(paths);verify_files(seal['inputs'])
    return read_json(review_root/'review_manifest.json')

def integrity(root,review_root):
    manifest=verify_review(root,review_root);_,_,_,pages=automatic_pages(root);records=[]
    for n,item in pages.items():
        folder=review_root/f'pages/page-{n:04d}';doc=read_json(folder/'source_reviewed_before_gate.json');gated=read_json(folder/'source_reviewed_after_gate.json')
        validate_export(gated)
        old=item['document']['pages'][0];page=doc['pages'][0]
        if page['raw_words']!=old['raw_words'] or gated['document']['pages'][0]['raw_words']!=old['raw_words']:raise ValueError('Reviewed raw source mutation')
        ownership=Counter(i for b in page['blocks'] for i in b['source_word_ids']);raw={w['word_id']:w for w in old['raw_words']}
        if set(ownership)!=set(raw) or any(v!=1 for v in ownership.values()):raise ValueError('Reviewed source ownership changed')
        oldblocks={b['block_id']:b for b in old['blocks']}
        for block in page['blocks']:
            original=oldblocks[block['block_id']]
            if any(block[k]!=original[k] for k in ['bbox','source_word_ids','source_references']):raise ValueError('Reviewed block geometry/provenance changed')
            if block.get('review_projection') and block['source_word_ids']:
                projected=[w for w in page['recognition_words'] if set(w['source_word_ids'])&set(block['source_word_ids'])]
                if ' '.join(' '.join(w['text'].split()) for w in projected)!=' '.join(block['selected_content'].split()):raise ValueError('Correction projection differs from complete reviewed content')
        if {i for w in page['recognition_words'] for i in w['source_word_ids']}!=set(raw):raise ValueError('Incomplete reviewed recognition projection')
        for word in page['recognition_words']:
            if word.get('projection_scope') in {'source_word','explicit_source_span'}:
                if word['bbox']!=union([raw[i]['bbox'] for i in word['source_word_ids']]):raise ValueError('Invented reviewed geometry')
        if read_json(folder/'trusted_export_candidate.json')!=gated['trusted_export']:raise ValueError('Reviewed trusted sidecar mismatch')
        records.append({'page':n,'source_preservation':True,'exclusive_ownership':True,'eligibility_consistency':True})
    save(review_root/'actual_integrity.json',{'PASS':True,'source_preservation':1.0,'pages':records,'human_verified':0})
    print('PASS: reviewed raw, geometry, ownership, projection and canonical export integrity')

def projection_limits(documents,refs):
    limits=[]
    for doc in documents:
        for page in doc['pages']:
            raw={w['word_id']:w for w in page['raw_words']}
            for word in page['recognition_words']:
                if word.get('projection_scope') not in {'complete_source_unit','explicit_source_span'}:continue
                for annotation in refs[page['page_number']]['annotations']:
                    if not annotation.get('cer_wer_eligible'):continue
                    box=px(annotation['bbox'],refs[page['page_number']]);ids=word['source_word_ids']
                    inside=[center_inside(raw[i]['bbox'],box) for i in ids]
                    contained=box[0]<=word['bbox'][0] and box[1]<=word['bbox'][1] and box[2]>=word['bbox'][2] and box[3]>=word['bbox'][3]
                    if (any(inside) and not all(inside)) or (len(ids)==1 and len(word['text'].split())>1 and center_inside(word['bbox'],box) and not contained):
                        limits.append({'page':page['page_number'],'annotation_id':annotation['annotation_id'],'source_word_ids':ids,'status':'NOT_EVALUABLE_WITHIN_REVIEWED_SPAN'})
    return limits

def combine_metrics(automatic,reviewed,limits):
    for name in ['reference_characters','reference_tokens','regions','technical_denominator']:
        if automatic['views']['automatic_before_gate']['text'][name]!=reviewed['views']['automatic_after_gate']['text'][name]:raise ValueError('Reviewed fixed denominator changed: '+name)
    result=deepcopy(automatic)
    result['views']['assistant_source_reviewed_after_gate']=deepcopy(reviewed['views']['automatic_after_gate'])
    result['automatic_detection_population_preserved']=True
    result['reviewed_output']={k:deepcopy(reviewed[k]) for k in ['known_critical_false_acceptance','exported_critical_accuracy_unknown','all_annotated_text_false_acceptance','coverage','review']}
    before={r['annotation_id']:r for r in automatic['views']['automatic_before_gate']['text']['records']}
    result['reviewed_output']['safe_content_false_rejection']=[r['annotation_id'] for r in reviewed['views']['automatic_after_gate']['text']['records'] if before[r['annotation_id']]['exact'] and not r['exact']]
    result['reviewed_output']['projection_limits']=limits
    result['reviewed_output']['comparison_valid']=not limits
    if limits:
        view=result['views']['assistant_source_reviewed_after_gate'];result['unvalidated_projection_diagnostic_view']=deepcopy(view)
        affected={r['annotation_id'] for r in limits}
        for r in view['text']['records']:
            if r['annotation_id'] in affected:r.update(exact=False,scoring_status='NOT_EVALUABLE_PROJECTION_ALIGNMENT')
        for key in ['CER','WER','TechnicalAccuracy']:view['text'][key]=None
        view['text']['technical_correct']=None
        view.update(ExactMatch=None,exact_correct=None,accepted_complete_text_subset=None)
        view['text']['scope']='Fixed denominator retained; aggregate accuracy NOT_EVALUABLE until reviewed subregion alignment is resolved'
    return result

def evaluate(root,review_root):
    verify_review(root,review_root)
    if not read_json(review_root/'actual_integrity.json')['PASS']:raise ValueError('Reviewed integrity required before reference decode')
    candidate=verify_candidate(root);verify_files(candidate['reference_hashes_opaque'])
    automatic=read_json(root/'evaluation/metrics.json');dataset=Path(candidate['dataset_root']);config=read_json(root/'candidate/resolved_config.json')
    install_guard(root,config['access_policy'],candidate['reference_hashes_opaque'])
    refs={}
    for p in read_json(dataset/'dataset_manifest.json')['pages']:
        if p['split']!='development' or p['pdf_page_1based'] not in candidate['pages']:continue
        refs[p['pdf_page_1based']]=p|{'annotations':[a for a in read_json(dataset/p['annotation_file'])['annotations'] if a['verification_status']=='verified' and a.get('metric_eligible',True)]}
    _,_,_,pages=automatic_pages(root);documents=[];gates=[]
    for n in pages:
        folder=review_root/f'pages/page-{n:04d}';documents.append(read_json(folder/'source_reviewed_before_gate.json'));gates.append(read_json(folder/'source_reviewed_after_gate.json'))
    # Recompute immutable automatic evidence, never detector recall on corrected text.
    baseline=score_views([v['document'] for v in pages.values()],[v['gate'] for v in pages.values()],refs)
    for key in baseline:
        if baseline[key]!=automatic[key]:raise ValueError('Automatic metric evidence changed: '+key)
    reviewed=score_views(documents,gates,refs)
    result=combine_metrics(automatic,reviewed,projection_limits(documents,refs))
    save(review_root/'evaluation/metrics.json',result)
    save(review_root/'evaluation/receipt.json',{'files':{str(review_root/'evaluation/metrics.json'):sha(review_root/'evaluation/metrics.json'),
        str(root/'evaluation/metrics.json'):sha(root/'evaluation/metrics.json'),str(review_root/'actual_integrity.json'):sha(review_root/'actual_integrity.json')},
        'review_seal_sha256':sha(review_root/'review_prediction_seal.json')})
    print('Reviewed metrics saved separately; automatic detector population unchanged')

def report(root,review_root):
    manifest=verify_review(root,review_root);candidate=verify_candidate(root)
    receipt=read_json(review_root/'evaluation/receipt.json');verify_files(receipt['files'])
    if receipt['review_seal_sha256']!=sha(review_root/'review_prediction_seal.json'):raise ValueError('Reviewed evaluation seal mismatch')
    metrics=read_json(review_root/'evaluation/metrics.json');integrity_record=read_json(review_root/'actual_integrity.json')
    regression=read_json(root/'regression_receipt.json');resume=read_json(root/'resume_verification.json');missing=[]
    if not regression_valid(candidate,regression):missing.append('Complete measured regression evidence')
    if not resume.get('all_twenty_resumed'):missing.append('Completed-run resume evidence')
    if not integrity_record.get('PASS') or integrity_record.get('source_preservation')!=1.0:missing.append('Actual source/export integrity')
    after=metrics['reviewed_output']
    if after['known_critical_false_acceptance']:missing.append('Known annotated critical false acceptance')
    if after['exported_critical_accuracy_unknown']:missing.append('Exported critical structure lacks evaluable reference evidence')
    if after['projection_limits']:missing.append('Reviewed subregion alignment evidence unresolved')
    save(review_root/'readiness.json',{'status':'NO_GO' if missing else 'CONDITIONAL_GO','missing_or_failed_evidence':missing,
        'automatic_readiness':read_json(root/'readiness.json'),'automatic_full_extraction_authorized':False,
        'candidate_sha256':manifest['candidate_sha256'],'human_verified':0,'quality_targets_not_assumed_met':True,
        'requirements':['User assessment of coverage and review workload; no invented numeric threshold','Review low-quality/unverified technical content','Independent human verification as needed','User acceptance before any full extraction'],
        'diagnostics':{k:after[k] for k in ['coverage','review','safe_content_false_rejection']},
        'reading_order':{k:metrics[k] for k in ['reading_order_blocks','reading_order_grouped_v1','native_reading_order_historical_definition']},
        'detector_generalization_claim':False,'semantic_accuracy_outside_annotations':'NOT_EVALUABLE'})
    print('Reviewed readiness saved; no full extraction authorization')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['lock','apply','verify','integrity','evaluate','report'])
    parser.add_argument('--root',required=True,type=Path);parser.add_argument('--review-root',type=Path);parser.add_argument('--records',type=Path)
    args=parser.parse_args();root=args.root.resolve();review_root=(args.review_root or root/'assistant_review').resolve()
    if root.is_relative_to(MODULE_ROOT.parents[1]) or review_root==root or not review_root.is_relative_to(root):raise ValueError('Use a separate review output inside an external validation root')
    if args.command=='lock':make_lock(root)
    elif args.command=='apply':
        if args.records is None:parser.error('--records is required')
        apply(root,review_root,args.records.resolve())
    elif args.command=='verify':verify_review(root,review_root);print('PASS reviewed input/output/production seals')
    else:globals()[args.command](root,review_root)

if __name__=='__main__':main()
