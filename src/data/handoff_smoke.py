"""Copy only the delivery inventory and verify runtime with old workspace access denied."""
import argparse,json,os,shutil,subprocess,sys,time
from pathlib import Path
from kb_candidate.common import read,write,file_sha as sha

PROBE=r'''
import sys,os,json,socket
root=os.path.abspath(sys.argv[1]);old=os.path.abspath(sys.argv[2]);output=sys.argv[3]
def under(path,base):
    try:return os.path.commonpath([os.path.normcase(path),os.path.normcase(base)])==os.path.normcase(base)
    except ValueError:return False
denied=[]
def audit(event,args):
    if event not in {'open','os.listdir','os.scandir','os.chdir'} or not args:return
    path=args[0]
    if not isinstance(path,(str,bytes,os.PathLike)):return
    absolute=os.path.abspath(os.fsdecode(path))
    if under(absolute,old) and not under(absolute,root):
        denied.append([event,absolute]);raise PermissionError('Old workspace access denied')
sys.addaudithook(audit)
for forbidden in [os.path.join(old,'.local','ocr-foundation-23a','.venv-ocr-baseline','pyvenv.cfg'),os.path.join(old,'axiom-ai4industry-2026','data','knowledge_base_candidates','selected_candidate','manifest.json')]:
    try:open(forbidden,'rb');raise AssertionError('Guard failed')
    except PermissionError:pass
if len(denied)!=2:raise AssertionError('Filesystem guard not exercised')
def deny(*args,**kwargs):raise PermissionError('Network disabled')
socket.socket=deny;socket.create_connection=deny;socket.getaddrinfo=deny
try:socket.create_connection(('example.invalid',443));raise AssertionError('Network guard failed')
except PermissionError:pass
sys.path=[p for p in sys.path if p and not under(os.path.abspath(p),old)]
sys.path.insert(0,os.path.join(root,'src','data'))
from kb_candidate.common import digest
import kb_candidate.package as package
package.build_index=deny;package.pack=deny
from kb_handoff import validate_corpus,verify_delivery
candidate=package.Candidate(os.path.join(root,'data','knowledge_base_candidates','selected_candidate'))
delivery=verify_delivery(root,os.path.join(root,'data','handoff','delivery_manifest.json'))
corpus=validate_corpus(root,os.path.join(root,'data','structured_corpus','corpus_source_refined'),candidate,os.path.join(root,'data','handoff','resource_manifest.json'))
baseline=json.load(open(os.path.join(root,'data','handoff','runtime_baseline.json'),encoding='utf-8'))
for query,expected in baseline['ranking'].items():
    if digest(candidate.search(query,50))!=expected:raise AssertionError('Ranking/evidence changed')
if len(denied)!=2:raise AssertionError('Runtime attempted access to old workspace')
thirdparty=[name for name,m in sys.modules.items() if getattr(m,'__file__',None) and 'site-packages' in str(m.__file__).casefold() and not under(os.path.abspath(m.__file__),root)]
if thirdparty:raise AssertionError('External third-party imports: '+str(thirdparty))
result={'PASS':True,'interpreter':sys.executable,'base_prefix':sys.base_prefix,'python':sys.version,'isolated_mode':bool(sys.flags.isolated),'network_blocked':True,'old_workspace_access_blocked':True,'guard_denials_exercised':denied,'unexpected_old_workspace_accesses':0,'third_party_imports':thirdparty,'index_reconstruction_disabled':True,'ranking_queries_identical':len(baseline['ranking']),'chunks':len(candidate.chunks),'eligible_units':len(candidate.units),'delivery':delivery,'corpus':corpus,'knowledge_base_authorized':False}
# The receipt is written by the parent; stdout is the sole output channel.
print(json.dumps(result,ensure_ascii=False))
'''

def run(repo,destination,python,output,package=None):
    if destination.exists():raise FileExistsError('Use a fresh independent smoke root')
    manifest=read(repo/'data/handoff/delivery_manifest.json');copied=[]
    if package:
        from handoff_transfer import unpack
        unpack(package,destination);copied=list(manifest['files'])
        for base in ['src/data','tests/data']:
            for source in (repo/base).rglob('*'):
                if source.is_file() and source.suffix in {'.py','.json','.txt','.md'}:
                    target=destination/source.relative_to(repo);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)

    else:
        destination.mkdir(parents=True)
        for relative,checksum in manifest['files'].items():
            source=repo/relative;target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            if sha(target)!=checksum:raise ValueError('Smoke copy checksum mismatch')
            copied.append(relative)
        target=destination/'data/handoff/delivery_manifest.json';target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/'data/handoff/delivery_manifest.json',target)
    runtime=destination/'.venv-kb';env={k:v for k,v in os.environ.items() if not k.startswith(('AXIOM_','PYTHON','VIRTUAL_ENV','CONDA','UV_'))};env['PATH']=os.pathsep.join(p for p in env.get('PATH','').split(os.pathsep) if '.local' not in p.casefold());env['PYTHONIOENCODING']='utf-8'
    subprocess.run([str(python),'-I','-B','-m','venv','--without-pip',str(runtime)],cwd=destination,env=env,check=True,capture_output=True)
    interpreter=runtime/'Scripts/python.exe';begin=time.perf_counter();result=subprocess.run([str(interpreter),'-I','-B','-c',PROBE,str(destination),str(repo.parent),'unused'],cwd=destination,env=env,text=True,encoding='utf-8',capture_output=True,timeout=180)
    if result.returncode:
        write(output/'independent_failure.json',{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr});raise RuntimeError('Independent runtime smoke failed; inspect receipt')
    receipt=json.loads(result.stdout);receipt['seconds']=time.perf_counter()-begin;receipt['product_root']=str(destination);receipt['copied_files']=len(copied)
    commands=[]
    for command in ['verify-data','status','validate','search']:
        commandline=[str(interpreter),'-B','src/data/kb.py',command]
        if command=='search':commandline+=['--query','Điều kiện truyền thông RS-485','--top-k','3']
        completed=subprocess.run(commandline,cwd=destination,env=env,text=True,encoding='utf-8',capture_output=True,timeout=180)
        if completed.returncode:raise RuntimeError('README command failed: '+command+' '+completed.stderr)
        commands.append({'command':command,'exit_code':completed.returncode,'stdout_sha256':__import__('hashlib').sha256(completed.stdout.encode()).hexdigest()})
    negative=[]
    for arguments in [['search','--top-k','-1'],['status','--candidate','data/knowledge_base_candidates/missing']]:
        completed=subprocess.run([str(interpreter),'-B','src/data/kb.py',*arguments],cwd=destination,env=env,text=True,encoding='utf-8',capture_output=True)
        if completed.returncode!=2:raise RuntimeError('Invalid/missing artifact handling failed')
        negative.append({'arguments':arguments,'expected_exit_code':2,'actual_exit_code':completed.returncode})
    index=destination/'data/knowledge_base_candidates/selected_candidate/index/inverted.json';original=index.read_bytes()
    try:
        index.write_bytes(b'{}\n');completed=subprocess.run([str(interpreter),'-B','src/data/kb.py','status'],cwd=destination,env=env,text=True,encoding='utf-8',capture_output=True)
        if completed.returncode!=2:raise RuntimeError('Real candidate test-copy corruption was not rejected')
        negative.append({'case':'temporarily corrupted index in independent disposable copy; original package untouched','expected_exit_code':2,'actual_exit_code':completed.returncode})
    finally:index.write_bytes(original)
    if sha(index)!=manifest['files']['data/knowledge_base_candidates/selected_candidate/index/inverted.json']:raise ValueError('Disposable copy restoration failed')
    receipt['readme_commands']=commands;receipt['negative_cli_tests']=negative;write(output/'independent_smoke.json',receipt);write(output/'smoke_copy_inventory.json',{'root':str(destination),'files':copied,'runtime_environment':str(runtime),'source_manifest_sha256':sha(repo/'data/handoff/delivery_manifest.json')});print(json.dumps({'PASS':True,'ranking_queries_identical':receipt['ranking_queries_identical'],'old_workspace_blocked':True,'network_blocked':True,'runtime_python':str(interpreter)},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2]);parser.add_argument('--destination',type=Path,required=True);parser.add_argument('--python',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--package',type=Path);a=parser.parse_args();run(a.repo,a.destination,a.python,a.output,a.package)
