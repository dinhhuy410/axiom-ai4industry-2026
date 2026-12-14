"""Reference-free production extraction for cleaning/review, never KB authorization."""
import argparse,datetime,json,os,subprocess,sys,time,uuid
from collections import Counter
from copy import deepcopy
from pathlib import Path
import psutil
from configuration import MODULE_ROOT,validate
from ocr_pipeline.storage import sha,canonical,read_json,Store,stable_id
from ocr_pipeline.runner import required_valid
from ocr_pipeline.eligibility import validate_export

PAGES=list(range(1,272))
BASE=MODULE_ROOT.parents[1]/'data/production_extraction'

def hashes(files):
    for p,h in files.items():
        if sha(p)!=h:raise ValueError('Hash mismatch: '+p)

def production_config(config,dataset,benchmark,source_hash):
    result=deepcopy(config);policy=result['access_policy']
    policy['denied_pages_by_source']=deepcopy(policy.get('denied_pages_by_source',{}))
    released=policy['denied_pages_by_source'].pop(source_hash,[])
    if any(n not in PAGES for n in released):raise ValueError('Invalid authorized source page scope')
    policy['annotation_roots']=sorted(set(policy.get('annotation_roots',[])+[str(dataset),str(benchmark)]))
    return result,released

def prepare(root,benchmark):
    from validation import verify_candidate
    candidate=verify_candidate(benchmark);original=read_json(benchmark/'candidate/resolved_config.json')
    config,released=production_config(original,Path(candidate['dataset_root']).resolve(),benchmark,candidate['source_pdf_sha256'])
    validate(config,True)
    import pymupdf
    with pymupdf.open(candidate['source_pdf']) as pdf:
        if len(pdf)!=271:raise ValueError('Expected exactly 271 source pages')
    if root.exists():raise FileExistsError('Choose a fresh production root; preserve previous runs')
    files={p:h for p,h in candidate['files'].items() if not Path(p).resolve().is_relative_to(Path(candidate['dataset_root']).resolve()) and not Path(p).resolve().is_relative_to(benchmark)}
    for folder in [MODULE_ROOT,MODULE_ROOT.parents[1]/'tests/data']:
        files.update({str(p.resolve()):sha(p) for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts})
    root.mkdir(parents=True);store=Store(root);store.json('production_config.json',config)
    store.json('production_manifest.json',{'purpose':'Production extraction for cleaning and source review only; no evaluation, tuning or KB ingestion',
        'pages':PAGES,'source_pdf':candidate['source_pdf'],'source_hash':candidate['source_pdf_sha256'],'files':files,
        'config_sha256':sha(root/'production_config.json'),'config_hash':canonical(config),'released_source_pages':released,
        'inherited_candidate_sha256':sha(benchmark/'candidate/manifest.json'),'benchmark_config_sha256':sha(benchmark/'candidate/resolved_config.json'),
        'blocked_reference_roots':config['access_policy']['annotation_roots'],'source_review_input':False,'automatic_readiness':'NO_GO','knowledge_base_authorized':False})
    print('Prepared separate production configuration:',root)

def verify(root,environment=True):
    manifest=read_json(root/'production_manifest.json');config=read_json(root/'production_config.json')
    if manifest['pages']!=PAGES or sha(root/'production_config.json')!=manifest['config_sha256'] or canonical(config)!=manifest['config_hash']:raise ValueError('Production selection/configuration changed')
    hashes(manifest['files'])
    if sha(manifest['source_pdf'])!=manifest['source_hash']:raise ValueError('Production PDF changed')
    if config['access_policy'].get('denied_pages_by_source',{}).get(manifest['source_hash']):raise ValueError('Production selection still isolated')
    if config['access_policy']['annotation_roots']!=manifest['blocked_reference_roots']:raise ValueError('Reference isolation changed')
    validate(config,environment)
    return manifest,config

def expected_identity(manifest):
    return {'source_hash':manifest['source_hash'],'config_hash':manifest['config_hash'],'pages':PAGES,'image_manifest_hash':None}

def check_identity(root,manifest):
    identity=read_json(root/'run/run_identity.json')
    if identity['identity']!=expected_identity(manifest) or identity['run_id']!=canonical(expected_identity(manifest)):raise ValueError('Stale production run identity')
    return identity['run_id']

def cleanup(processes):
    live=[]
    for p in processes:
        try:
            if p.is_running():p.terminate();live.append(p)
        except psutil.Error:pass
    _,alive=psutil.wait_procs(live,timeout=3)
    for p in alive:
        try:p.kill()
        except psutil.Error:pass
    psutil.wait_procs(alive,timeout=3)

def monitor(command,root,config):
    store=Store(root);tag=uuid.uuid4().hex;log=store.path('launches/'+tag+'.log')
    started=time.monotonic();peak=0.;minimum=psutil.virtual_memory().available/2**20;known={};reason=None;exit_code=None
    with log.open('xb') as stream:
        child=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT)
        try:
            parent=psutil.Process(child.pid);known[parent.pid]=parent
            last=-1
            while child.poll() is None:
                try:
                    for p in parent.children(recursive=True):known[p.pid]=p
                    peak=max(peak,sum(p.memory_info().rss for p in known.values() if p.is_running())/2**20)
                except psutil.Error:pass
                minimum=min(minimum,psutil.virtual_memory().available/2**20)
                elapsed=time.monotonic()-started
                if int(elapsed)//10!=last:
                    last=int(elapsed)//10
                    states=Counter()
                    for directory in (root/'run/pages').glob('page-*'):
                        checkpoints=sorted(directory.glob('attempt-*/completion.json'))
                        try:
                            if checkpoints:states[read_json(checkpoints[-1])['status']]+=1
                        except (OSError,ValueError):pass
                    print('Elapsed',round(elapsed),'s; pages completed',states['COMPLETE']+states['COMPLETE_WITH_UNRESOLVED'],'/271; states',dict(states),'RAM available',round(minimum),'MiB',flush=True)
                if minimum<config['stop_RAM_MiB']:reason='low_memory';break
                if elapsed>config['budget_seconds']:reason='processing_budget';break
                time.sleep(config['sampling_seconds'])
            if reason:cleanup(list(reversed(list(known.values()))))
            exit_code=child.wait(timeout=10)
        except KeyboardInterrupt:reason='interrupted';exit_code=130
        except Exception:reason='orchestrator_error';raise
        finally:
            try:
                for p in psutil.Process(child.pid).children(recursive=True):known[p.pid]=p
            except psutil.Error:pass
            cleanup(list(reversed(list(known.values()))))
            if child.poll() is None:child.kill();child.wait()
            store.json('launches/'+tag+'.json',{'seconds':time.monotonic()-started,'exit_code':exit_code,'stop_reason':reason,
                'sampled_concurrent_RSS_MiB':peak,'minimum_available_RAM_MiB':minimum,'log':str(log),'includes':'CLI/model/OCR tree; shared memory may be counted twice'})
    if reason or exit_code:raise RuntimeError('Extraction stopped: '+str(reason or exit_code)+'; preserve outputs and use resume')

def extract(root,resume=False):
    manifest,config=verify(root)
    if psutil.virtual_memory().available/2**20<config['start_model_RAM_MiB']:raise RuntimeError('Release RAM above model-start guard before extraction')
    if resume:check_identity(root,manifest)
    elif (root/'run').exists():raise FileExistsError('Existing run: use resume without changing configuration')
    command=[sys.executable,'-B',str(MODULE_ROOT/'cli.py'),'run','--config',str(root/'production_config.json'),
        '--source-pdf',manifest['source_pdf'],'--pages','1-271','--output',str(root/'run')]
    if resume:command.append('--resume')
    monitor(command,root,config)

def latest(root):
    paths=sorted((root/'run').glob('processing_manifest-*.json'))
    if not paths:
        identity=read_json(root/'run/run_identity.json');records=[]
        for folder in sorted((root/'run/pages').glob('page-*')):
            attempts=sorted(folder.glob('attempt-*/completion.json'))
            if attempts:records.append(read_json(attempts[-1]))
        return {'identity':identity['identity'],'run_id':identity['run_id'],'results':records,'all_required_outputs_present':False}
    return read_json(paths[-1])

def collect(root,complete=True):
    manifest,config=verify(root,False);run_id=check_identity(root,manifest);run=latest(root)
    if run['identity']!=expected_identity(manifest) or run['run_id']!=run_id:raise ValueError('Manifest identity mismatch')
    numbers=[r['page_number'] for r in run['results']]
    if len(numbers)!=len(set(numbers)) or not set(numbers)<=set(PAGES):raise ValueError('Duplicate/unexpected production pages')
    if complete and (sorted(numbers)!=PAGES or not run['all_required_outputs_present']):raise ValueError('All 271 pages must complete; use resume')
    return manifest,run,run_id

def inspect_page(folder,record,source_hash):
    if not required_valid(folder,record['identity']):raise ValueError('Corrupt/incomplete checkpoint: '+str(folder))
    if read_json(folder/'completion.json')!=record:raise ValueError('Manifest/checkpoint mismatch')
    before=read_json(folder/'automatic_before_gate.json');gated=read_json(folder/'automatic_after_gate.json');validate_export(gated)
    page=before['pages'][0];actual=gated['document']['pages'][0]
    page_input=read_json(folder/'page_input.json')
    if Path(page['source_image']).resolve()!=folder.resolve()/'source.png':raise ValueError('Source image outside fresh attempt')
    for key in ['document_id','source_hash','page_number','source_image','source_image_sha256','config_hash','width','height','dpi']:
        if page[key]!=page_input[key] or page[key]!=actual[key]:raise ValueError('Page provenance mismatch: '+key)
    if before['source_hash']!=source_hash or page['source_hash']!=source_hash or page['page_number']!=record['page_number'] or page['raw_words']!=actual['raw_words']:raise ValueError('Source/page/raw mismatch')
    raw={w['word_id']:w for w in page['raw_words']};owned=Counter(i for b in page['blocks'] for i in b['source_word_ids'])
    if len(raw)!=len(page['raw_words']) or set(owned)!=set(raw) or any(n!=1 for n in owned.values()):raise ValueError('Lost/duplicate native spans')
    if any(w['word_id']!=stable_id(source_hash,page['page_number'],'word',w['native_index']) for w in raw.values()):raise ValueError('Unstable native source ID')
    if {i for w in page['recognition_words'] for i in w['source_word_ids']}!=set(raw):raise ValueError('Recognition spans missing')
    if read_json(folder/'trusted_export_candidate.json')!=gated['trusted_export'] or read_json(folder/'unresolved_content.json')!=gated['unresolved_content'] or read_json(folder/'review_queue.json')!=gated['review_queue']:raise ValueError('Canonical sidecar mismatch')
    if read_json(folder/'timings.json')['render_status']!='FRESH_RENDER':raise ValueError('Fresh production render required')
    blocks={b['block_id']:b for b in page['blocks']}
    for b in blocks.values():
        for reference in b['source_references']:
            if reference['image']!=page['source_image'] or reference['sha256']!=page['source_image_sha256'] or reference['word_ids']!=b['source_word_ids']:raise ValueError('Block source reference mismatch')
        if b['content_type']=='table_cell':
            linked=[c for c in blocks[b['parent_id']]['structured_payload']['cells'] if c.get('unified_block_id')==b['block_id']]
            if len(linked)!=1 or linked[0]['text']!=b['selected_content']:raise ValueError('Parent/cell projection mismatch')
    return page,gated

def integrity(root):
    manifest,run,run_id=collect(root);files={};records=[]
    for r in run['results']:
        folder=Path(r['artifact_directory']).resolve()
        if not folder.is_relative_to((root/'run').resolve()) or r['identity']!=canonical([run_id,r['page_number']]):raise ValueError('Attempt identity/path mismatch')
        page,gated=inspect_page(folder,r,manifest['source_hash'])
        if page['config_hash']!=manifest['config_hash']:raise ValueError('Page config mismatch')
        files.update({str(p):sha(p) for p in folder.rglob('*') if p.is_file()})
        records.append({'page':r['page_number'],'status':r['status'],'native_words':len(page['raw_words'])})
    files[str(root/'production_manifest.json')]=sha(root/'production_manifest.json')
    paths=sorted((root/'run').glob('processing_manifest-*.json'));files[str(paths[-1])]=sha(paths[-1])
    Store(root).json('reports/integrity-'+uuid.uuid4().hex+'.json',{'PASS':True,'pages':records,'files':files,'source_preservation':1.0,
        'semantic_accuracy':'NOT_EVALUATED','knowledge_base_authorized':False})
    print('PASS: 271 pages, checkpoints, ownership, hashes and canonical exports; semantic accuracy not evaluated')

def statistics(root):
    manifest,run,run_id=collect(root,False);counts=Counter();blocks=Counter();queue=Counter();words=accepted=0;times=[];page_rows=[]
    for r in run['results']:
        counts[r['status']]+=1;page_rows.append({k:r.get(k) for k in ['page_number','status','seconds','failed_components','errors']});times.append(r['seconds'])
        folder=Path(r['artifact_directory']).resolve()
        if not folder.is_relative_to((root/'run').resolve()) or r['identity']!=canonical([run_id,r['page_number']]):raise ValueError('Attempt identity/path mismatch')
        if r['status'] not in {'COMPLETE','COMPLETE_WITH_UNRESOLVED'}:continue
        page,gated=inspect_page(folder,r,manifest['source_hash']);blocks.update(b['content_type'] for b in page['blocks']);queue.update(q['severity'] for q in gated['review_queue']['items'])
        words+=len(page['raw_words']);accepted+=gated['coverage']['accepted_export_word_count']
    launches=[read_json(p) for p in (root/'launches').glob('*.json')]
    result={'page_selection':PAGES,'page_status_counts':dict(counts),'missing_pages':sorted(set(PAGES)-{r['page_number'] for r in run['results']}),
        'per_page':page_rows,'block_counts':dict(blocks),'review_queue':dict(queue),'native_words_on_complete_pages':words,
        'accepted_export_words':accepted,'accepted_coverage':accepted/words if words else None,'coverage_scope':'Complete checkpoints only, not missing/failed pages',
        'sum_selected_page_seconds':sum(times),'launches':launches,'total_launch_seconds':sum(r['seconds'] for r in launches),
        'output_bytes':sum(p.stat().st_size for p in root.rglob('*') if p.is_file()),'accuracy':'NOT_EVALUATED; no benchmark references read',
        'automatic_readiness':'NO_GO','knowledge_base_authorized':False}
    path=Store(root).json('reports/statistics-'+uuid.uuid4().hex+'.json',result);print(path)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['prepare','preflight','extract','resume','integrity','statistics'])
    parser.add_argument('--root',required=True,type=Path);parser.add_argument('--benchmark-root',type=Path)
    args=parser.parse_args();root=args.root.resolve()
    if root==BASE.resolve() or not root.is_relative_to(BASE.resolve()):raise ValueError('Use a distinct run under data/production_extraction/')
    if args.command=='prepare':
        if args.benchmark_root is None:parser.error('--benchmark-root is required for prepare')
        prepare(root,args.benchmark_root.resolve())
    elif args.command=='preflight':
        verify(root);available=psutil.virtual_memory().available/2**20
        print('Resource integrity PASS; available RAM',round(available),'MiB; disk free',round(psutil.disk_usage(str(root)).free/2**30,2),'GiB')
        if available<read_json(root/'production_config.json')['start_model_RAM_MiB']:raise RuntimeError('RAM below unchanged model-start guard; release memory')
    elif args.command=='extract':extract(root)
    elif args.command=='resume':extract(root,True)
    else:globals()[args.command](root)

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as error:print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(130 if isinstance(error,KeyboardInterrupt) else 2)
