"""Local source-bound chunk experiments and candidate-only index operations."""
import argparse,json,os,subprocess,sys,time,shutil
from pathlib import Path
from kb_candidate.common import read,lines,write,write_lines,file_sha,digest,inventory,verify_files,canonical

def prepare(args):
    from kb_candidate.preflight import capture
    from kb_candidate.loader import load
    from kb_candidate.dataset import freeze
    from recovery_corpus import validate
    corpus=args.corpus.resolve();root=args.work.resolve();validate(corpus);capture(args.repo.resolve(),corpus,root);loaded=load(corpus)
    write_lines(root/'canonical_collection.jsonl',loaded['units']);write(root/'documents.json',loaded['document']);write(root/'trusted_loader_summary.json',loaded['summary']);write(root/'unresolved_ids.json',loaded['unresolved_unit_ids'])
    for name in ['question_observations.json','evaluation_text_catalog.jsonl']:
        write_lines(root/name,lines(args.question_seed/name)) if name.endswith('jsonl') else write(root/name,read(args.question_seed/name))
    print(canonical(freeze(root)))

def verify_protected(args):
    root=args.work;protected=read(root/'protected_inputs.json');before=read(root/'preflight.json')
    failures=[p for p,h in protected['files'].items() if not Path(p).is_file() or file_sha(p)!=h]
    repo=args.repo.resolve();branch=subprocess.check_output(['git','branch','--show-current'],cwd=repo,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    if failures or branch!=before['branch'] or head!=before['HEAD']:raise ValueError('Protected artifacts or Git identity changed: '+str(failures[:3]))
    after=subprocess.check_output(['git','status','--porcelain','--untracked-files=all'],cwd=repo,text=True);baseline=before['git_status']
    # Existing working tree is preserved by content hashes; new paths are separately scoped.
    new_paths=[str(p.relative_to(repo)).replace('\\','/') for p in repo.rglob('*') if p.is_file() and ('kb_candidate' in p.parts or p.name in {'kb_candidate_cli.py','test_kb_candidate.py'})]
    if any(not p.startswith(('src/data/','tests/data/','data/')) for p in new_paths):raise ValueError('Git scope violation')
    value={'PASS':True,'protected_files':len(protected['files']),'changed_protected_files':0,'branch':branch,'HEAD':head,'new_code_paths':new_paths,'git_status_after':after,'existing_working_tree_preserved':True,'knowledge_base_authorized':False}
    output=root/'protected_verification.json'
    if output.exists():
        if read(output)['HEAD']!=head:raise ValueError('Verification identity mismatch')
    else:write(output,value)
    print('Protected verification PASS',len(protected['files']))

def tests(args):
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8');start=time.perf_counter()
    if not env.get('AXIOM_RESOURCE_ROOT') or not env.get('AXIOM_OCR_PYTHON'):raise ValueError('Set AXIOM_RESOURCE_ROOT and AXIOM_OCR_PYTHON for full OCR regression; load/search do not need them')
    output=args.work/'regression_verified'
    if output.exists():raise FileExistsError('Preserve existing regression run')
    legacy=subprocess.run([sys.executable,'-B',str(args.repo/'src/data/recovery_regression.py'),str(output),str(args.repo/'src/data/config/ocr.json')],cwd=args.repo,env=env,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if legacy.returncode:
        print(legacy.stdout[-2400:]);return legacy.returncode
    result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests/data','-p','test_kb_candidate.py'],cwd=args.repo,env=env,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    import re
    count=re.search(r'Ran (\d+) tests?',result.stdout);target=args.work/'verified_test_results.json';historical=read(output/'receipt.json')
    if target.exists():raise FileExistsError('Preserve existing test receipt; use a new work root for changed code')
    write(target,{'PASS':result.returncode==0 and historical['PASS'],'tests':historical['checks']+int(count[1]) if count else None,'existing_regression':historical['checks'],'new_tests':int(count[1]) if count else None,'returncode':result.returncode,'seconds':time.perf_counter()-start,'output':legacy.stdout+result.stdout,'test_implementation_sha256':file_sha(Path(args.repo)/'tests/data/test_kb_candidate.py'),'initial_discovery_failure':'Baseline-only discovery cannot run specialist cv2 tests; original environment-aware regression runner used without changing dependencies'})
    print(result.stdout[-2400:]);return result.returncode

def build_candidates(args):
    from kb_candidate.experiments import identity,guard
    from kb_candidate.package import build,Candidate
    selection=read(args.work/'selection.json')
    if selection['identity']!=identity(args.work):raise ValueError('Frozen implementation identity changed')
    guard(args.work);units=lines(args.work/'canonical_collection.jsonl');doc=read(args.work/'documents.json');config=selection['configuration'];seal=file_sha(args.work/'dataset_seal.json')
    manifests=[]
    for destination in [args.candidate,args.work/'candidate_rebuild']:
        if destination.exists():
            candidate=Candidate(destination);manifest=candidate.manifest
        else:manifest=build(destination,units,doc,config,selection['identity']['corpus'],seal)
        manifests.append(manifest)
    if manifests[0]!=manifests[1]:raise ValueError('Deterministic rebuild mismatch')
    receipt={'PASS':True,'deterministic_rebuild':True,'manifest_sha256':file_sha(args.candidate/'manifest.json'),'canonical_artifact_count':len(manifests[0]['files']),'package_bytes':sum(p.stat().st_size for p in args.candidate.rglob('*') if p.is_file()),'candidate':str(args.candidate.resolve()),'rebuild':str((args.work/'candidate_rebuild').resolve()),'knowledge_base_authorized':False}
    if not (args.work/'build_receipt.json').exists():write(args.work/'build_receipt.json',receipt)
    print(canonical(receipt))

def offline(args):
    # A separate Python process blocks sockets before importing candidate code.
    output=(args.work/'offline_portability.json').resolve()
    if output.exists():raise FileExistsError('Preserve offline receipt')
    script="import socket,sys\ndef deny(*a,**k): raise PermissionError('network disabled for candidate verification')\nsocket.socket=deny\nsocket.create_connection=deny\nsocket.getaddrinfo=deny\nfrom kb_candidate.package import offline_probe\noffline_probe(sys.argv[1],sys.argv[2])"
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',PYTHONPATH=str((args.repo/'src/data').resolve()))
    subprocess.run([sys.executable,'-B','-c',script,str((args.work/'candidate_rebuild').resolve()),str(output)],cwd=args.work,env=env,check=True)
    from kb_candidate.package import Candidate
    original=Candidate(args.candidate);rows=original.search('Điều kiện truyền thông RS-485 và tốc độ truyền',5);ranking=digest([(r['chunk_id'],r['raw_score']) for r in rows])
    if ranking!=read(output)['ranking_sha256']:raise ValueError('Portable ranking differs')
    print('Actual socket-blocked load/search and alternate root ranking parity PASS')

def main():
    repo=Path(__file__).resolve().parents[2];parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['prepare','experiment','final-evaluate','build','validate','search','offline-check','test','verify-protected','report']);parser.add_argument('--repo',type=Path,default=repo);parser.add_argument('--work',type=Path,default=repo/'data/kb_development/experiment_run');parser.add_argument('--corpus',type=Path,default=repo/'data/structured_corpus/corpus_source_refined');parser.add_argument('--candidate',type=Path,default=repo/'data/knowledge_base_candidates/selected_candidate');parser.add_argument('--question-seed',type=Path,default=repo/'data/kb_development/experiment_run');parser.add_argument('--query',default='Điều kiện truyền thông RS-485');parser.add_argument('--top-k',type=int,default=5);args=parser.parse_args()
    if args.command=='prepare':prepare(args)
    elif args.command=='experiment':
        from kb_candidate.experiments import run
        print(canonical(run(args.work)))
    elif args.command=='final-evaluate':
        from kb_candidate.experiments import final_evaluation
        print(canonical(final_evaluation(args.work)))
    elif args.command=='build':build_candidates(args)
    elif args.command in {'validate','search'}:
        from kb_candidate.package import Candidate
        candidate=Candidate(args.candidate)
        if args.command=='validate':print(canonical({'PASS':True,'integrity':candidate.integrity,'knowledge_base_authorized':False}))
        else:print(canonical(candidate.search(args.query,args.top_k)))
    elif args.command=='offline-check':offline(args)
    elif args.command=='test':return tests(args)
    elif args.command=='verify-protected':verify_protected(args)
    elif args.command=='report':
        from kb_candidate_report import report
        report(args)
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,RuntimeError,FileExistsError) as error:
        print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(2)
