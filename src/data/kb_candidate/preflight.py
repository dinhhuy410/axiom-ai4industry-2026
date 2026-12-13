"""Read-only corpus verification and immutable input capture."""
import json,sqlite3,sys,subprocess,time,shutil,importlib.metadata,os
from pathlib import Path
from .common import read,file_sha,write,inventory,verify_files

def capture(repo,corpus,output):
    if output.exists():raise FileExistsError('Use a new development output root')
    manifest=read(corpus/'manifest.json');verify_files(corpus,manifest['outputs'])
    for name in ['recovery_seal.json','assessment_seal.json']:
        s=read(corpus/name)
        if s['corpus_manifest_sha256']!=file_sha(corpus/'manifest.json'):raise ValueError('Corpus seal mismatch')
        for field in ['implementation_and_reviews','implementation','outputs']:
            for p,h in s.get(field,{}).items():
                if file_sha(p)!=h:raise ValueError('Companion input mismatch')
    if read(corpus/'document.json')['knowledge_base_authorized'] is not False:raise ValueError('Unexpected source authorization')
    protected={str(corpus/p):h for p,h in inventory(corpus).items()}
    prior=repo/'data/source_recovery/recovery_run/protected_inputs.json'
    protected.update(read(prior)['files'])
    seal=Path(os.environ['AXIOM_PREDICTION_SEAL']) if os.environ.get('AXIOM_PREDICTION_SEAL') else None
    if seal is not None and seal.exists():protected.update(read(seal)['files']);protected[str(seal)]=file_sha(seal)
    for base in ['src','tests','docs']:
        for p in (repo/base).rglob('*'):
            if p.is_file() and p.suffix in {'.py','.md','.json','.txt'} and 'kb_candidate' not in p.parts and not p.name.startswith(('kb_','test_kb_')):protected[str(p)]=file_sha(p)
    for p in [repo/'AGENTS.md',repo/'README.md',repo/'.gitignore',repo/'data/README.md']:protected[str(p)]=file_sha(p)
    import psutil
    ram=psutil.virtual_memory().available;disk=shutil.disk_usage(repo).free
    if ram<512*1024**2 or disk<512*1024**2:raise RuntimeError('Insufficient resources for candidate build')
    db=sqlite3.connect(':memory:');db.execute('CREATE VIRTUAL TABLE probe USING fts5(text)');db.close()
    branch=subprocess.check_output(['git','branch','--show-current'],cwd=repo,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip();status=subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True)
    output.mkdir(parents=True);write(output/'protected_inputs.json',{'files':protected,'corpus_manifest_sha256':file_sha(corpus/'manifest.json')})
    write(output/'preflight.json',{'PASS':True,'branch':branch,'HEAD':head,'git_status':status,'corpus':str(corpus),'corpus_hash':file_sha(corpus/'manifest.json'),'python':sys.version,'interpreter':sys.executable,'ram_available_bytes':ram,'disk_free_bytes':disk,'sqlite_version':sqlite3.sqlite_version,'fts5_available':True,'index_contract':'No implemented team serialization/tokenizer; local Data/KB adapter is provisional','knowledge_base_authorized':False,'started_epoch':time.time()})
    print('Preflight PASS; protected files',len(protected))
