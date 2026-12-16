"""Frozen Development validation orchestration; inference is an explicit Terminal action."""
import argparse,datetime,json,os,subprocess,sys,time,math,statistics
import psutil
from collections import Counter
from pathlib import Path
from configuration import MODULE_ROOT,load_config,validate
from ocr_pipeline.storage import sha,read_json,canonical,install_guard
from ocr_pipeline.eligibility import VERSION,validate_export
from ocr_pipeline.runner import required_valid

PAGES=[16,20,26,33,34,35,45,69,70,80,92,102,103,117,149,169,178,180,270,271]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
def event(root,stage,**data):
    with (root/'events.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'UTC':utc(),'stage':stage,**data})+'\n')
def verify_files(files):
    for p,digest in files.items():
        if not Path(p).is_file() or sha(p)!=digest:raise ValueError('Frozen file mismatch: '+p)
def verify_candidate(root):
    manifest=read_json(root/'candidate/manifest.json');verify_files(manifest['files'])
    if sha(root/'candidate/resolved_config.json')!=manifest['config_sha256']:raise ValueError('Frozen config mismatch')
    return manifest

def fast_resources(config):
    return {str((Path(config['tessdata_fast'])/(name+'.traineddata')).resolve()):sha(Path(config['tessdata_fast'])/(name+'.traineddata')) for name in ['eng','vie']}
def run_manifest(root):
    files=sorted((root/'run').glob('processing_manifest-*.json'))
    if not files:raise ValueError('No extraction manifest; run extract in Terminal')
    result=read_json(files[-1])
    if sorted(r['page_number'] for r in result['results'])!=PAGES or not result['all_required_outputs_present']:raise ValueError('All twenty pages must complete; preserve attempts and use extract --resume')
    return result
def verify_predictions(root):
    verify_candidate(root);seal=read_json(root/'prediction_seal.json');verify_files(seal['files'])
    if seal['candidate_sha256']!=sha(root/'candidate/manifest.json'):raise ValueError('Candidate/prediction identity mismatch')
    return seal
def freeze(root,dataset):
    config,_=load_config();checks=validate(config,True);manifest=read_json(dataset/'dataset_manifest.json')
    selected=[p for p in manifest['pages'] if p['split']=='development']
    if sorted(p['pdf_page_1based'] for p in selected)!=PAGES:raise ValueError('Development split differs from the authorized twenty pages')
    config['access_policy']['annotation_roots']=[str((dataset/'annotations').resolve())]
    files={str(p):sha(p) for base in [MODULE_ROOT,MODULE_ROOT.parents[1]/'tests/data'] for p in base.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    files.update({p:sha(p) for model in config['models'].values() for p in model['files']})
    files.update({p:sha(p) for p in config['traineddata']});files[config['engine']]=sha(config['engine']);files[config['dictionary']]=sha(config['dictionary'])
    fast=fast_resources(config);files.update(fast)
    source=MODULE_ROOT.parents[1]/'data/raw/Data-AI4I-Hackathon.pdf'
    if config.get('source_pdf_sha256') and sha(source)!=config['source_pdf_sha256']:raise ValueError('Source PDF differs from the approved candidate')
    files[str(source)]=sha(source)
    for p in [dataset/'dataset_manifest.json',dataset/'evaluation_protocol.md',dataset/'dataset_lock.json']:files[str(p)]=sha(p)
    # Opaque binary hashes only; annotation decoding is evaluator-only after prediction seal.
    annotations={str((dataset/p['annotation_file']).resolve()):sha(dataset/p['annotation_file']) for p in selected}
    environments={}
    for label,py in [('baseline',sys.executable),('specialist',config['python_specialist'])]:
        names=[line.split('==')[0] for line in (MODULE_ROOT/f'requirements-{label}.txt').read_text().splitlines() if line and not line.startswith('#')]
        code='import json,sys,importlib.metadata as m; print(json.dumps({"python":sys.version,"packages":{n:m.version(n) for n in '+repr(names)+'}}))'
        environments[label]=json.loads(subprocess.check_output([py,'-B','-c',code],text=True,encoding='utf-8'))
    save(root/'candidate/resolved_config.json',config)
    save(root/'candidate/manifest.json',{'UTC':utc(),'state':'FROZEN','pages':PAGES,'source_pdf':str(source),'source_pdf_sha256':sha(source),'files':files,
      'config_sha256':sha(root/'candidate/resolved_config.json'),'reference_hashes_opaque':annotations,'dataset_root':str(dataset),'gate_protocol':VERSION,
      'fast_traineddata':fast,'regression_groups':__import__('validation_regression').expected_groups(MODULE_ROOT),
      'dependencies':environments,'dependency_pin_files':[str(MODULE_ROOT/f'requirements-{n}.txt') for n in ['baseline','specialist']],
      'environment_checks':checks,'historical_baseline_path':str(dataset.parent/'pipeline_integration/evaluation_ready/development_metrics.json'),
      'extraction_input_contract':'Source PDF + frozen config + exact pages only. No annotations, cached renders, historical predictions or correction records.'})
    event(root,'candidate_frozen',candidate_sha256=sha(root/'candidate/manifest.json'),references_decoded=False)
    print('FROZEN',root/'candidate/manifest.json',sha(root/'candidate/manifest.json'))
def extract(root,resume=False,verify_resume=False):
    candidate=verify_candidate(root);output=root/'run'
    if verify_resume:run_manifest(root)
    if not verify_resume and psutil.virtual_memory().available/2**20<read_json(root/'candidate/resolved_config.json')['start_model_RAM_MiB']:raise RuntimeError('Release RAM to at least the configured model-start guard before extraction')
    event(root,'extraction_started',resume=resume,reference_input=False)
    command=[sys.executable,'-B',str(MODULE_ROOT/'cli.py'),'run','--config',str(root/'candidate/resolved_config.json'),'--source-pdf',candidate['source_pdf'],
      '--pages',','.join(map(str,PAGES)),'--output',str(output)]
    if resume:command.append('--resume')
    process=subprocess.Popen(command);samples=0;peak=0.;minimum=psutil.virtual_memory().available/2**20;started=time.perf_counter();incomplete_samples=0
    try:
        while process.poll() is None:
            try:
                parent=psutil.Process(process.pid);tree=[parent]+parent.children(recursive=True)
                peak=max(peak,(psutil.Process().memory_info().rss+sum(p.memory_info().rss for p in tree))/2**20);samples+=1
            except psutil.Error:incomplete_samples+=1
            minimum=min(minimum,psutil.virtual_memory().available/2**20);time.sleep(.05)
    except KeyboardInterrupt:
        try:
            children=psutil.Process(process.pid).children(recursive=True)
            for child in reversed(children):child.terminate()
            process.terminate();process.wait(timeout=5)
        except (psutil.Error,subprocess.TimeoutExpired):
            if process.poll() is None:process.kill()
        raise
    index=len(list(root.glob('extraction_resources-*.json')))
    save(root/f'extraction_resources-{index:03d}.json',{'UTC':utc(),'seconds':time.perf_counter()-started,'exit_code':process.returncode,'samples':samples,'incomplete_samples':incomplete_samples,
      'sampling_seconds':.05,'sampled_concurrent_sum_RSS_MiB':peak if samples else None,'minimum_available_RAM_MiB':minimum,'includes':'orchestrator + CLI + model/OCR children; shared pages may be counted more than once'})
    event(root,'extraction_finished',exit_code=process.returncode)
    if process.returncode:raise RuntimeError('Extraction incomplete; retain output, release RAM, use extract --resume')
    run=run_manifest(root)
    if verify_resume:
        if sorted(run['resumed_pages'])!=PAGES or run['model_resource_records']:raise ValueError('Completed-run resume did not skip all model inference')
        save(root/'resume_verification.json',{'UTC':utc(),'all_twenty_resumed':True,'model_calls':0,'seconds':run['seconds']})
def seal(root):
    candidate=verify_candidate(root);run=run_manifest(root);files={}
    expected={'source_hash':candidate['source_pdf_sha256'],'config_hash':canonical(read_json(root/'candidate/resolved_config.json')),'pages':PAGES,'image_manifest_hash':None}
    if run['identity']!=expected or run['run_id']!=canonical(expected):raise ValueError('Run is not the frozen fresh-render candidate')
    for item in run['results']:
        folder=Path(item['artifact_directory'])
        if item['identity']!=canonical([run['run_id'],item['page_number']]) or not folder.resolve().is_relative_to((root/'run').resolve()) or not required_valid(folder,item['identity']):raise ValueError('Incomplete/stale checkpoint: '+str(folder))
        if read_json(folder/'timings.json')['render_status']!='FRESH_RENDER':raise ValueError('Fresh PDF rendering required')
        for p in folder.rglob('*'):
            if p.is_file():files[str(p)]=sha(p)
    save(root/'prediction_seal.json',{'UTC':utc(),'candidate_sha256':sha(root/'candidate/manifest.json'),'files':files,'pages':PAGES,'reference_inputs':0})
    event(root,'predictions_sealed',files=len(files));print('SEALED: twenty pages, raw OCR and three automatic views')
def integrity(root):
    candidate=verify_candidate(root);verify_predictions(root);run=run_manifest(root);records=[]
    for item in run['results']:
        folder=Path(item['artifact_directory']);before=read_json(folder/'automatic_before_gate.json');gated=read_json(folder/'automatic_after_gate.json');validate_export(gated)
        if before['source_hash']!=candidate['source_pdf_sha256']:raise ValueError('Output provenance does not match frozen source')
        if read_json(folder/'trusted_export_candidate.json')!=gated['trusted_export']:raise ValueError('Trusted sidecar mismatch')
        for page in gated['document']['pages']:
            original=next(p for p in before['pages'] if p['page_number']==page['page_number']);ownership=Counter(i for b in page['blocks'] for i in b['source_word_ids']);raw={w['word_id'] for w in page['raw_words']}
            ok=raw==set(ownership) and all(v==1 for v in ownership.values()) and page['raw_words']==original['raw_words'] and sha(page['source_image'])==page['source_image_sha256']
            projected={i for w in page['recognition_words'] for i in w['source_word_ids']}
            ok=ok and projected==raw and all(w['word_id']==__import__('ocr_pipeline.storage',fromlist=['stable_id']).stable_id(before['source_hash'],page['page_number'],'word',w['native_index']) for w in page['raw_words'])
            blocks={b['block_id']:b for b in page['blocks']}
            for b in blocks.values():
                if b['content_type']=='table_cell':
                    parent=blocks[b['parent_id']];linked=[c for c in parent['structured_payload']['cells'] if c.get('unified_block_id')==b['block_id']]
                    ok=ok and len(linked)==1 and linked[0]['text']==b['selected_content']
            if not ok:raise ValueError('Source ownership/raw/image integrity failure')
            records.append({'page':page['page_number'],'raw_words':len(raw),'source_preservation':True,'exclusive_ownership':True,'eligibility_consistency':True})
    save(root/'actual_integrity.json',{'UTC':utc(),'PASS':True,'pages':records,'scope':'Canonical export, versioned checkpoints, sidecar equality, raw ownership and image hashes; semantic correctness is evaluated separately'})
    print('PASS: actual twenty-page integrity and canonical eligibility')
def evaluate(root):
    candidate=verify_candidate(root);verify_predictions(root);run=run_manifest(root);dataset=Path(candidate['dataset_root'])
    # Fail closed on any changed reference, without decoding it first.
    verify_files(candidate['reference_hashes_opaque']);out=root/'evaluation'
    if out.exists():raise FileExistsError('Evaluation output already exists; preserve it')
    out.mkdir();config=read_json(root/'candidate/resolved_config.json');install_guard(root,config['access_policy'],candidate['reference_hashes_opaque'])
    event(root,'reference_decode_started',prediction_seal_sha256=sha(root/'prediction_seal.json'))
    manifest=read_json(dataset/'dataset_manifest.json');refs={};excluded=Counter();documents=[];gates=[]
    for p in manifest['pages']:
        if p['split']!='development' or p['pdf_page_1based'] not in PAGES:continue
        annotations=read_json(dataset/p['annotation_file'])['annotations'];kept=[]
        for a in annotations:
            if a['verification_status']=='verified' and a.get('metric_eligible',True):kept.append(a)
            else:excluded[a['content_type']]+=1
        refs[p['pdf_page_1based']]=p|{'annotations':kept}
    for item in run['results']:
        folder=Path(item['artifact_directory']);documents.append(read_json(folder/'automatic_before_gate.json'));gates.append(read_json(folder/'automatic_after_gate.json'))
    from production_metrics import score_views
    result=score_views(documents,gates,refs);result.update(pages=PAGES,excluded_annotations_by_type=dict(excluded),reference_access_after_seal=True)
    historical=Path(candidate['historical_baseline_path'])
    if historical.is_file():
        old=read_json(historical);numbers=old['pages'];common={n:p for n,p in refs.items() if n in numbers};fresh=score_views(documents,gates,common)
        archived=historical.parent.parent;old_config=read_json(archived/'candidate_config_resume_ready.json');protection=read_json(archived/'protected_before.json').get('evaluation_dataset',{})
        same_protocol=protection.get('evaluation_protocol.md')==sha(dataset/'evaluation_protocol.md')
        same_refs=all(protection.get(str((dataset/p['annotation_file']).relative_to(dataset)))==sha(dataset/p['annotation_file']) for p in common.values())
        primitive_same=old_config.get('algorithm_sources',{}).get('metrics.py')==sha(MODULE_ROOT/'ocr_pipeline/metrics.py')
        comparisons={}
        for view,new in fresh['views'].items():
            previous=old['views'][view]['text'];current=new['text'];compatible=all(current[k]==previous[k] for k in ['reference_characters','reference_tokens','regions','technical_denominator']) and same_protocol and same_refs and primitive_same
            comparisons[view]={'compatible_text_metrics':compatible,'old_CER':previous['CER'],'fresh_common_CER':current['CER'],'old_WER':previous['WER'],'fresh_common_WER':current['WER'],
              'CER_delta':current['CER']-previous['CER'] if compatible and current['CER'] is not None else None,'scope':'Same archived sample only; structured metric changes are not compared directly'}
        result['historical_comparison']={'pages':numbers,'protocol_hash_matches':same_protocol,'reference_hashes_match':same_refs,'text_primitive_hash_matches':primitive_same,'views':comparisons}
    save(out/'metrics.json',result);event(root,'evaluation_finished',metrics_sha256=sha(out/'metrics.json'));print('Evaluation saved',out/'metrics.json')
def performance(root):
    verify_predictions(root);run=run_manifest(root);times=[];stages=Counter();resources=[];size=0;queues=[]
    for item in run['results']:
        folder=Path(item['artifact_directory']);times.append(item['seconds']);timing=read_json(folder/'timings.json');stages.update({k:v for k,v in timing.items() if isinstance(v,(int,float))})
        queues.append({'page':item['page_number'],'severity':dict(Counter(i['severity'] for i in read_json(folder/'review_queue.json')['items']))})
        size+=sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())
        for p in folder.rglob('result.json'):
            data=read_json(p)
            if 'observed_process_tree_RSS_MiB' in data:resources.append(data)
    records=run['model_resource_records'];p95=sorted(times)[math.ceil(.95*len(times))-1]
    # A resume manifest has no model records; collect the initial successful fresh run.
    fresh=next((read_json(p) for p in sorted((root/'run').glob('processing_manifest-*.json')) if read_json(p).get('all_required_outputs_present') and not read_json(p)['resumed_pages']),None)
    if fresh:records=fresh['model_resource_records']
    total_size=sum(p.stat().st_size for p in (root/'run').rglob('*') if p.is_file());estimate=[]
    for name,value in [('optimistic',min(times)),('expected',statistics.mean(times)),('conservative',p95*1.5)]:
        estimate.append({'scenario':name,'machine_seconds_271_pages':value*271,'review_time':'UNKNOWN: no measured production review sessions','total_with_review':'UNKNOWN','output_bytes_estimate':total_size/20*271})
    result={'pages':20,'per_page_seconds':times,'mean':statistics.mean(times),'median':statistics.median(times),'p95_nearest_rank':p95,'stage_seconds':dict(stages),
      'measured_fresh_run_machine_seconds':fresh['seconds'] if fresh else None,'warm_or_mixed_retry_scope':fresh is None,'page_artifact_bytes':size,'total_run_bytes_including_attempts_RPC_and_logs':total_size,'per_page_review_severity':queues,
      'model_worker_sampled_RSS_MiB':max([r['observed_RSS_MiB'] for r in records] or [0]),'OCR_tree_sampled_RSS_MiB':max([r['observed_process_tree_RSS_MiB'] for r in resources] or [0]),
      'minimum_sampled_available_RAM_MiB':min([r['minimum_RAM_MiB'] for r in records]+[r['minimum_available_RAM_MiB'] for r in resources]) if records or resources else None,
      'cadence_seconds':.05,'concurrent_parent_plus_worker_samples':[read_json(p) for p in sorted(root.glob('extraction_resources-*.json'))],'source_review_time':'UNKNOWN','scenarios_INFERRED':estimate,
      'warning':'Selected Development pages are not representative of all 271 pages; estimates exclude review, retries and pauses. Partial attempts are retained and not hidden in the measured logs.'}
    save(root/'performance.json',result);print('Performance summary saved')
def summary(root):
    candidate=verify_candidate(root);verify_predictions(root);metrics=read_json(root/'evaluation/metrics.json');integrity=read_json(root/'actual_integrity.json')
    regression=read_json(root/'regression_receipt.json') if (root/'regression_receipt.json').exists() else {};resume=read_json(root/'resume_verification.json') if (root/'resume_verification.json').exists() else {}
    missing=[]
    if not regression_valid(candidate,regression):missing.append('Complete measured regression evidence')
    if not resume.get('all_twenty_resumed'):missing.append('Completed-run resume evidence')
    if not integrity.get('PASS'):missing.append('Actual source/export integrity')
    if metrics['known_critical_false_acceptance']:missing.append('Known annotated critical false acceptance')
    if metrics['exported_critical_accuracy_unknown']:missing.append('Exported critical structure lacks evaluable reference evidence')
    status='NO_GO' if missing else 'CONDITIONAL_GO'
    save(root/'readiness.json',{'status':status,'missing_or_failed_evidence':missing,'automatic_full_extraction_authorized':False,
      'quality_targets_not_assumed_met':True,'requirements':['Review low-quality/unverified technical content','Independent human verification as needed','User acceptance before any full extraction'],
      'semantic_accuracy_outside_annotations':'NOT_EVALUABLE','candidate_sha256':sha(root/'candidate/manifest.json')})
    print(status,missing)

def regression_valid(candidate,receipt):
    if 'regression_groups' not in candidate:return receipt.get('actual_checks')==80 and receipt.get('exit_code')==0
    from validation_regression import receipt_passes
    return receipt_passes(receipt,candidate['regression_groups'])
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['freeze','verify','regression','extract','resume','seal','evaluate','integrity','performance','report'])
    parser.add_argument('--root',type=Path,default=MODULE_ROOT.parents[2]/'.local/production_validation');parser.add_argument('--dataset-root',type=Path);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    root=args.root.resolve()
    # Validation output must stay outside the repository.
    if root.is_relative_to(MODULE_ROOT.parents[1]):raise ValueError('Validation artifacts must be outside the repository')
    root.mkdir(parents=True,exist_ok=True)
    if args.command=='freeze':freeze(root,(args.dataset_root or Path(os.environ['AXIOM_RESOURCE_ROOT'])/'ocr_evaluation').resolve())
    elif args.command=='verify':verify_candidate(root);print('PASS frozen candidate')
    elif args.command=='extract':extract(root,args.resume)
    elif args.command=='resume':extract(root,True,True)
    elif args.command=='seal':seal(root)
    elif args.command=='evaluate':evaluate(root)
    elif args.command=='integrity':integrity(root)
    elif args.command=='performance':performance(root)
    elif args.command=='report':summary(root)
    else:
        from validation_regression import run
        run(root,MODULE_ROOT,save)

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as error:print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(130 if isinstance(error,KeyboardInterrupt) else 2)
