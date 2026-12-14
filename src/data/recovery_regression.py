"""Measure the complete existing regression suite and recovery contract tests."""
import os,sys,subprocess,json,re
from pathlib import Path
from validation_regression import count_actual

def run(output,config):
    output.mkdir(parents=True,exist_ok=False);module=Path(__file__).resolve().parent;repo=module.parents[1]
    groups=[('legacy_cli',80,[sys.executable,'-B',str(module/'cli.py'),'tests','--config',str(config),'--output',str(output/'legacy')])]
    for name,count in [('test_production_validation',13),('test_remediation',21),('test_review_projection',21),('test_validation_compatibility',24),('test_production',25),('test_cleaning',23),('test_source_recovery',43)]:groups.append((name,count,[sys.executable,'-B',str(repo/'tests/data'/(name+'.py'))]))
    receipts=[];env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',PYTHONPATH=str(module))
    for name,expected,command in groups:
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',env=env,timeout=240);log=result.stdout+result.stderr
        (output/(name+'.log')).write_text(log,encoding='utf-8');actual=count_actual(log,output/'legacy' if name=='legacy_cli' and result.returncode==0 else None)
        item={'name':name,'expected':expected,'actual':actual,'exit_code':result.returncode};receipts.append(item);print(json.dumps(item),flush=True)
        if result.returncode or actual!=expected:break
    receipt={'PASS':len(receipts)==len(groups) and all(g['actual']==g['expected'] and g['exit_code']==0 for g in receipts),'groups':receipts,'checks':sum(g['actual'] for g in receipts),'existing_expected':207,'new_expected':43}
    (output/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    if not receipt['PASS']:raise ValueError('Regression failed; inspect retained logs')

import time
from kb_candidate.common import read,write,file_sha
def run_product_tests(args):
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

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--product':
        from types import SimpleNamespace
        sys.exit(run_product_tests(SimpleNamespace(repo=Path(__file__).resolve().parents[2],work=Path(sys.argv[2]).resolve())))
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
