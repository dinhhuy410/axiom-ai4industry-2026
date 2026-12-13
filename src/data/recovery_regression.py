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
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
