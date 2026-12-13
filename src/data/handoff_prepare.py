"""Prepare portable source bindings and a reviewable per-file cleanup plan."""
import argparse,collections,json,os,shutil,subprocess,sys,time
from pathlib import Path
from handoff_audit import read,write,sha,walk

def capture(repo,output,source):
    sys.path.insert(0,str(source));from kb_candidate.package import Candidate
    from kb_candidate.common import digest
    from kb_candidate.loader import load
    corpus=repo/'data/structured_corpus/corpus_source_refined';candidate=Candidate(repo/'data/knowledge_base_candidates/selected_candidate');loaded=load(corpus)
    if loaded['units']!=candidate.units:raise ValueError('Trusted loader/candidate units differ')
    questions=[json.loads(l)['query'] for l in (repo/'data/kb_development/experiment_run/final_questions.jsonl').read_text(encoding='utf-8').splitlines()]
    questions+=['Điều kiện truyền thông RS-485','Điện áp và chiều dài truyền RS-485','Ω và µs','zzzz_unknown_nonexistent']
    baseline={'candidate_manifest_sha256':sha(candidate.root/'manifest.json'),'chunks':len(candidate.chunks),'eligible_units':len(candidate.units),'units_digest':digest(candidate.units),'index_digest':digest(candidate.index.payload()),'ranking':{q:digest(candidate.search(q,50)) for q in questions},'trusted_loader':loaded['summary'],'runtime_source':str(source),'captured_epoch':time.time(),'ranking_comparison_only':True,'no_final_tuning':True}
    write(output/'runtime_baseline.json',baseline);print('Captured original runtime and trusted loader',len(questions),'queries')

def migrate(repo,output):
    corpus=repo/'data/structured_corpus/corpus_source_refined';doc=read(corpus/'document.json');resources={};migrations=[]
    for page in doc['pages']:
        source=Path(page['source_snapshot']);checksum=page['source_snapshot_sha256'];relative='data/provenance/snapshots/'+checksum+'.json';target=repo/relative
        if sha(source)!=checksum:raise ValueError('Source snapshot changed before migration')
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():shutil.copy2(source,target)
        if sha(target)!=checksum:raise ValueError('Migrated snapshot checksum mismatch')
        resources['snapshot:'+checksum]={'kind':'source_snapshot','sha256':checksum,'relative_path':relative,'pdf_page':page['pdf_page']}
        migrations.append({'old_path':str(source),'new_path':str(target),'sha256':checksum,'kind':'source_snapshot'})
        image=Path(page['source_image']);image_hash=page['source_image_sha256']
        if sha(image)!=image_hash:raise ValueError('Source image changed')
        resources['source_image:'+image_hash]={'kind':'source_image','sha256':image_hash,'pdf_page':page['pdf_page'],'relative_path':None,'external_relative_path':image.relative_to(repo/'data').as_posix(),'distribution':'not bundled; authorized external source package required for pixel inspection'}
    source=repo/'data/raw/Data-AI4I-Hackathon.pdf'
    if sha(source)!=doc['source_hash']:raise ValueError('Source PDF changed')
    resources['source_document:'+doc['source_hash']]={'kind':'source_pdf','sha256':doc['source_hash'],'relative_path':'data/raw/Data-AI4I-Hackathon.pdf','distribution':'local authorized source; excluded from processed data delivery manifest'}
    for name in ['source_reviews_final.json','reviewed_document_structure.json']:
        source=repo/'data/source_recovery/recovery_run'/name;target=repo/'data/provenance'/name;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():raise FileExistsError('Preserve migrated provenance')
        shutil.copy2(source,target)
        if sha(source)!=sha(target):raise ValueError('Provenance migration mismatch')
        migrations.append({'old_path':str(source),'new_path':str(target),'sha256':sha(source),'kind':'source_review_record'})
    handoff=repo/'data/handoff';write(handoff/'resource_manifest.json',{'schema':'portable_source_resources_v1','resources':resources,'source_hash':doc['source_hash'],'knowledge_base_authorized':False,'source_image_pixels_included':False});write(output/'migration_receipt.json',migrations)
    seed=repo/'data/kb_development/experiment_run'
    for name in ['acceptance_summary.json','candidate_report.md','acceptance_notes.md','final_failure_analysis.json','final_evaluation.json','selection.json','dataset_summary.json']:
        target=handoff/'quality'/name;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():raise FileExistsError('Preserve handoff quality snapshot')
        shutil.copy2(seed/name,target)
    write(output/'migration_summary.json',{'copied_snapshots':len(doc['pages']),'source_images':'external optional; not copied','preserved_review_files':2,'quality_reports':7,'knowledge_base_authorized':False})

def plan(workspace,output):
    repo=workspace/'axiom-ai4industry-2026';items=[json.loads(l) for l in (output/'workspace_inventory.jsonl').read_text(encoding='utf-8').splitlines()];previous=read(repo/'data/kb_development/experiment_run/protected_inputs.json')['files'];protected={Path(p).resolve() for p in previous};actions=[];counts=collections.Counter();sizes=collections.Counter();classified=[];inplace={}
    migrated={Path(e['old_path']).resolve() for e in read(output/'migration_receipt.json')}
    cache_roots=[workspace/'.local/ocr-foundation-23a/uv-cache',workspace/'.local/ocr-experiments/paddleocr_baseline/package_cache']
    archive_data=['data/kb_development','data/production_extraction','data/source_recovery'];archive_docs={'CLEANING.md','OPERATIONS.md','PRODUCTION.md','REMEDIATION.md','SOURCE_RECOVERY.md','VALIDATION_COMPATIBILITY.md','KB_CANDIDATE.md'}
    # Installed environments have no .pth reference to either download cache.
    for env in [workspace/'.local/ocr-foundation-23a/.venv-ocr-baseline',workspace/'.local/paddleocr_environment']:
        for path in (env/'Lib/site-packages').glob('*.pth'):
            if any(str(c).casefold() in path.read_text(encoding='utf-8',errors='replace').casefold() for c in cache_roots):raise ValueError('Cache is referenced by active environment')
    for row in items:
        path=workspace/row['path'];classification='KEEP';reason='Official code, shared ownership, final data or required rebuild/provenance';destination=None;runtime=False;rebuild=False;provenance=False;tests=False
        relative=path.relative_to(repo).as_posix() if path.is_relative_to(repo) else None
        if any(path.is_relative_to(c) for c in cache_roots):
            if path.resolve() in protected:raise ValueError('Protected cache file cannot be removed')
            classification='DELETE';reason='Regenerable package download/unpack cache; no installed .pth/config/runtime dependency; environments retained'
        elif relative and (any(relative==p or relative.startswith(p+'/') for p in archive_data) or relative.startswith('data/structured_corpus/') and not relative.startswith('data/structured_corpus/corpus_source_refined/') or relative.startswith('src/data/') and path.name in archive_docs):
            classification='ARCHIVE';reason='Sealed research, intermediate corpus, extraction/review evidence or consolidated technical documentation';destination='.archive/data_kb_handoff/research/'+relative.removeprefix('data/')
        elif row['path'].startswith('.local/'):
            if any(x in row['path'] for x in ['.venv-ocr-baseline/','uv-python/','paddleocr_environment/','tesseract_baseline/tesseract/','tesseract_baseline/tessdata/','text_ocr_optimization/models/','paddleocr_baseline/models/']):classification='KEEP';reason='Personal rebuild/test environment or pinned OCR resource; excluded from runtime delivery';rebuild=True
            else:classification='ARCHIVE';reason='Existing personal sealed research outside product; retained in place with checksum manifest';inplace[row['path']]=sha(path);provenance=True
        elif relative:
            runtime=relative.startswith(('src/data/kb_candidate/','data/knowledge_base_candidates/','data/structured_corpus/corpus_source_refined/')) or path.name in {'kb.py','kb_handoff.py'};rebuild=relative.startswith('src/data/');tests=relative.startswith('tests/data/');provenance=relative.startswith('data/raw/')
        if path.resolve() in migrated:classification='MIGRATE';reason='Verified portable source snapshot/review copy; historical original archived';provenance=True
        entry=dict(row,classification=classification,reason=reason,runtime_required=runtime,rebuild_required=rebuild,provenance_required=provenance,regression_required=tests,unique_evidence=classification=='ARCHIVE',regenerable=classification=='DELETE',git_status='ignored local assets' if relative and relative.startswith('data/') else 'untracked Data/KB or pre-existing modified README' if row['owner']=='Data/KB' else 'shared; unchanged')
        classified.append(entry);counts[classification]+=1;sizes[classification]+=row['bytes']
        if classification=='DELETE' or destination:
            action={'action':'ARCHIVE' if destination else classification,'path':row['path'],'sha256':sha(path),'bytes':row['bytes'],'reason':reason}
            if destination:action['destination']=destination
            else:action['regenerable_cache']=True
            actions.append(action)
    with (output/'cleanup_inventory.jsonl').open('x',encoding='utf-8') as stream:
        for entry in classified:stream.write(json.dumps(entry,ensure_ascii=False)+'\n')
    write(output/'cleanup_plan.json',{'actions':actions,'counts':dict(counts),'bytes':dict(sizes),'allowed_cache_roots':[str(p.relative_to(workspace)) for p in cache_roots],'archive_root':'.archive/data_kb_handoff','backup':'source_backup/backup_manifest.json','disk_free_before_bytes':shutil.disk_usage(workspace).free,'no_recursive_delete':True})
    archive=workspace/'.archive/data_kb_handoff';write(archive/'existing_research_manifest.json',{'files':inplace,'policy':'Valuable historical evidence retained in place outside product; no redundant backup copy','knowledge_base_authorized':False})
    print(json.dumps({'classification':dict(counts),'MiB':{k:round(v/1024**2,2) for k,v in sizes.items()},'actions':len(actions)}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['capture','migrate','plan']);p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2]);p.add_argument('--output',type=Path,required=True);p.add_argument('--runtime-source',type=Path);a=p.parse_args()
    if a.command=='capture':capture(a.repo,a.output,a.runtime_source)
    elif a.command=='migrate':migrate(a.repo,a.output)
    else:plan(a.repo.parent,a.output)
