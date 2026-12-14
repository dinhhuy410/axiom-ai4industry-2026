"""Resolve explicit local resources without importing native model libraries."""
import importlib.metadata,json,os,re,subprocess,sys
from pathlib import Path
MODULE_ROOT=Path(__file__).resolve().parent
def load_config(path=None):
    path=Path(path or MODULE_ROOT/'config/ocr.json').resolve()
    values=dict(os.environ,MODULE_ROOT=str(MODULE_ROOT))
    def expand(value):
        if isinstance(value,str):
            def replacement(match):
                key=match.group(1)
                if not values.get(key):raise ValueError('Set environment variable '+key)
                return values[key]
            return re.sub(r'\$\{([^}]+)\}',replacement,value)
        if isinstance(value,list):return [expand(v) for v in value]
        if isinstance(value,dict):return {expand(k):expand(v) for k,v in value.items()}
        return value
    return expand(json.loads(path.read_text(encoding='utf-8'))),path

def validate(config,environment=False):
    from ocr_pipeline.storage import sha
    checks={}
    pairs={config['engine']:config['engine_sha256'],config['dictionary']:config['dictionary_sha256'],**config['traineddata']}
    for model in config['models'].values():pairs.update(model['files'])
    for path,digest in pairs.items():
        if not Path(path).is_absolute():raise ValueError('Resource paths must resolve to absolute paths: '+path)
        checks[path]=Path(path).is_file() and sha(path)==digest
    checks['specialist_interpreter']=Path(config['python_specialist']).is_file()
    for name,digest in config['algorithm_sources'].items():checks['code/'+name]=sha(MODULE_ROOT/'ocr_pipeline'/name)==digest
    if not all(checks.values()):raise ValueError('Resource/code verification failed: '+str([k for k,v in checks.items() if not v]))
    if environment:
        if sys.version_info[:2]!=(3,12):raise ValueError('Use the existing Python 3.12 environment')
        for label,interpreter in [('baseline',sys.executable),('specialist',config['python_specialist'])]:
            requirements=(MODULE_ROOT/f'requirements-{label}.txt').read_text().splitlines()
            expected=dict(line.split('==',1) for line in requirements if line and not line.startswith('#'))
            code='import importlib.metadata as m,json; print(json.dumps({n:m.version(n) for n in '+repr(list(expected))+'}))'
            actual=json.loads(subprocess.check_output([interpreter,'-B','-c',code],text=True,encoding='utf-8'))
            if actual!=expected:raise ValueError(label+' dependency versions differ from pins')
            checks[label+'_dependencies']=True
    return checks
