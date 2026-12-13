"""Measured regression receipts; no inference or fabricated historical test passes."""
import ast,re,subprocess,sys
from pathlib import Path
from ocr_pipeline.storage import read_json

ADDITIONAL=['test_production_validation.py','test_remediation.py','test_review_projection.py','test_validation_compatibility.py']

def expected_groups(module):
    tests=module.parents[1]/'tests/data'
    result={'legacy_cli':80}
    for name in ADDITIONAL:
        tree=ast.parse((tests/name).read_text(encoding='utf-8'))
        result[name]=sum(isinstance(method,ast.FunctionDef) and method.name.startswith('test_') for cls in tree.body if isinstance(cls,ast.ClassDef) for method in cls.body)
    if result[ADDITIONAL[0]]!=13 or result[ADDITIONAL[1]]!=21:raise ValueError('Existing evaluator/remediation test population changed')
    return result

def count_actual(log,output=None):
    actual=sum(map(int,re.findall(r'Ran (\d+) tests?',log)))
    if output:
        for name in ['test_pipeline','test_review_contract','test_integration_edges','test_geometry']:
            report=read_json(output/name/'report.json')
            if report.get('status','PASS') not in {'PASS','SUCCESS'}:raise ValueError('Fixture failed: '+name)
            actual+=len(report.get('checks',report.get('records',[])))
    return actual

def receipt_passes(receipt,expected):
    return (receipt.get('schema')=='measured_regression_v2' and receipt.get('exit_code')==0 and
        receipt.get('expected_groups')==expected and receipt.get('actual_checks')==sum(expected.values()) and
        {g['name']:g['actual_checks'] for g in receipt.get('groups',[])}==expected and
        all(g['exit_code']==0 for g in receipt.get('groups',[])))

def run(root,module,save):
    from validation import verify_candidate
    candidate=verify_candidate(root);expected=candidate.get('regression_groups',expected_groups(module))
    output=root/'regression'
    if output.exists() or (root/'regression_receipt.json').exists():raise FileExistsError('Preserve regression history; choose a new validation root')
    output.mkdir();groups=[]
    for name,wanted in expected.items():
        command=[sys.executable,'-B',str(module/'cli.py'),'tests','--config',str(root/'candidate/resolved_config.json'),'--output',str(output/'cli')] if name=='legacy_cli' else [sys.executable,'-B',str(module.parents[1]/'tests/data'/name)]
        completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8');log=completed.stdout+completed.stderr
        actual=count_actual(log,output/'cli' if name=='legacy_cli' and completed.returncode==0 else None)
        groups.append({'name':name,'actual_checks':actual,'expected_checks':wanted,'exit_code':completed.returncode})
        with (output/(name+'.log')).open('x',encoding='utf-8') as stream:stream.write(log)
        if completed.returncode or actual!=wanted:break
    receipt={'schema':'measured_regression_v2','expected_groups':expected,'groups':groups,
        'actual_checks':sum(g['actual_checks'] for g in groups),'exit_code':0 if len(groups)==len(expected) and all(g['exit_code']==0 and g['actual_checks']==g['expected_checks'] for g in groups) else 2}
    save(root/'regression_receipt.json',receipt)
    if not receipt_passes(receipt,expected):raise ValueError('Measured complete regression did not pass; preserve receipt/logs')
    print('PASS:',receipt['actual_checks'],'measured regression checks')
