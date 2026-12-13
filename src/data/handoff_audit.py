"""Read-only workspace inventory and explicit checksum-backed cleanup operations."""
import argparse,ast,collections,hashlib,json,os,shutil,stat,subprocess,time
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,sort_keys=True,indent=2)

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))

def walk(root):
    for directory,folders,files in os.walk(root,followlinks=False):
        folders[:]=[name for name in folders if not Path(directory,name).is_junction() and not Path(directory,name).is_symlink()]
        for name in files:
            path=Path(directory,name)
            if path.is_symlink() or path.is_junction():continue
            yield path

def audit(workspace,output):
    if output.exists():raise FileExistsError('Use a fresh audit output')
    repo=workspace/'axiom-ai4industry-2026';output.mkdir(parents=True);items=[];groups=collections.defaultdict(lambda:{'files':0,'bytes':0});sizes=collections.defaultdict(list)
    for base in [repo,workspace/'.local']:
        for path in walk(base):
            if path.is_relative_to(output):continue
            info=path.stat();relative=path.relative_to(workspace).as_posix();parts=Path(relative).parts
            group='/'.join(parts[:3] if parts[0]=='.local' else parts[:2]);owner='Data/KB' if parts[0]=='.local' or len(parts)>1 and parts[1]=='data' or path.is_relative_to(repo/'src/data') or path.is_relative_to(repo/'tests/data') else 'SHARED_OR_OTHER'
            row={'path':relative,'bytes':info.st_size,'mtime_ns':info.st_mtime_ns,'owner':owner,'group':group};items.append(row);groups[group]['files']+=1;groups[group]['bytes']+=info.st_size
            if owner=='Data/KB' and info.st_size>=1024*1024:sizes[info.st_size].append(path)
    # Exact duplicate detection is bounded to potentially valuable large files.
    duplicates=[]
    for size,paths in sizes.items():
        if len(paths)<2:continue
        hashes=collections.defaultdict(list)
        for path in paths:hashes[sha(path)].append(str(path.relative_to(workspace)))
        for checksum,members in hashes.items():
            if len(members)>1:duplicates.append({'sha256':checksum,'bytes_each':size,'paths':members})
    with (output/'workspace_inventory.jsonl').open('x',encoding='utf-8') as stream:
        for row in items:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    imports=[];references=[]
    for base in [repo/'src/data',repo/'tests/data']:
        for path in walk(base):
            if path.suffix not in {'.py','.json','.md','.txt'}:continue
            text=path.read_text(encoding='utf-8',errors='replace')
            if path.suffix=='.py':
                try:
                    tree=ast.parse(text)
                    dependencies=sorted({n.module or '' for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)}|{a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names})
                    dynamic=[{'line':n.lineno,'call':ast.unparse(n)[:240]} for n in ast.walk(tree) if isinstance(n,ast.Call) and (isinstance(n.func,ast.Name) and n.func.id in {'__import__','eval','exec'} or isinstance(n.func,ast.Attribute) and n.func.attr in {'import_module','run','Popen','check_output'})]
                    imports.append({'path':str(path.relative_to(repo)),'imports':dependencies,'dynamic_and_process_calls':dynamic})
                except SyntaxError:imports.append({'path':str(path),'parse':'UNKNOWN'})
            hits=[{'line':n,'text':line.strip()[:350]} for n,line in enumerate(text.splitlines(),1) if '.local' in line or 'D:\\AI4Industry' in line or 'D:/AI4Industry' in line]
            if hits:references.append({'path':str(path.relative_to(repo)),'references':hits})
    git=lambda *args:subprocess.check_output(['git',*args],cwd=repo,text=True,encoding='utf-8')
    summary={'started_epoch':time.time(),'workspace':str(workspace),'repository':str(repo),'files':len(items),'bytes':sum(x['bytes'] for x in items),'groups':dict(groups),'duplicates_large':len(duplicates),'duplicate_detection_scope':'Data/KB files >=1 MiB sharing file size; checksum verified; no automatic equivalence inference for smaller files','branch':git('branch','--show-current').strip(),'HEAD':git('rev-parse','HEAD').strip(),'git_status':git('status','--porcelain'),'disk_free_bytes':shutil.disk_usage(workspace).free,'skipped_reparse_points':True}
    write(output/'audit_baseline.json',summary);write(output/'large_duplicates.json',duplicates);write(output/'import_graph.json',imports);write(output/'external_path_references.json',references)
    protected={}
    for base in [repo/'src',repo/'tests',repo/'docs']:
        for path in walk(base):protected[str(path.relative_to(repo))]=sha(path)
    for name in ['README.md','AGENTS.md','TEAM_AXIOM_AI_HUY_LEAD_V2.md','.gitignore','data/README.md']:
        protected[name]=sha(repo/name)
    for base in [repo/'data/structured_corpus/corpus_source_refined',repo/'data/knowledge_base_candidates/selected_candidate',repo/'data/kb_development/experiment_run']:
        for path in walk(base):protected[str(path.relative_to(repo))]=sha(path)
    write(output/'baseline_hashes.json',protected)
    print(json.dumps({'files':len(items),'GiB':round(summary['bytes']/1024**3,3),'large_duplicate_groups':len(duplicates),'free_GiB':round(summary['disk_free_bytes']/1024**3,2)}))

def backup(repo,archive,paths):
    if archive.exists():raise FileExistsError('Preserve backup')
    archive.mkdir(parents=True);manifest={}
    for relative in paths:
        source=(repo/relative).resolve()
        if not source.is_relative_to(repo.resolve()):raise ValueError('Unsafe backup source')
        target=archive/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        if sha(source)!=sha(target):raise ValueError('Backup checksum mismatch')
        manifest[relative]=sha(target)
    write(archive/'backup_manifest.json',manifest);return manifest

def apply(workspace,output):
    if (output/'cleanup_plan_seal.json').exists() and sha(output/'cleanup_plan.json')!=read(output/'cleanup_plan_seal.json')['sha256']:raise ValueError('Cleanup plan seal mismatch')
    plan=read(output/'cleanup_plan.json');receipt=[];workspace=workspace.resolve();journal=output/'cleanup_journal.jsonl'
    prior={e['path']:e for e in (json.loads(line) for line in journal.read_text(encoding='utf-8').splitlines())} if journal.exists() else {}
    log=journal.open('a' if journal.exists() else 'x',encoding='utf-8')
    for entry in plan['actions']:
        source=(workspace/entry['path']).resolve()
        if not source.is_relative_to(workspace) or source==workspace:raise ValueError('Unsafe cleanup target')
        if source.is_symlink() or source.is_junction():raise ValueError('Reparse cleanup target')
        if entry['path'] in prior:
            completed=prior[entry['path']]
            if source.exists():raise ValueError('Completed cleanup source reappeared')
            if entry['action'] in {'ARCHIVE','MIGRATE'} and sha(workspace/entry['destination'])!=entry['sha256']:raise ValueError('Completed relocation changed')
            receipt.append(completed);continue
        # Every action lists exact files; a directory is never recursively deleted.
        if not source.is_file() or sha(source)!=entry['sha256']:raise ValueError('Changed/missing cleanup source')
        if entry['action']=='MIGRATE':
            target=(workspace/entry['destination']).resolve()
            if not target.is_relative_to(workspace/'axiom-ai4industry-2026/data/provenance') or sha(target)!=entry['sha256']:raise ValueError('Verified portable migration target is missing or unsafe')
            source.unlink()
        elif entry['action']=='ARCHIVE':
            target=(workspace/entry['destination']).resolve()
            if not target.is_relative_to(workspace/'.archive') or target.exists():raise ValueError('Unsafe archive target')
            target.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(source),str(target))
            if sha(target)!=entry['sha256']:raise ValueError('Archive checksum mismatch')
        elif entry['action']=='DELETE':
            if entry.get('regenerable_cache'):
                allowed=[(workspace/p).resolve() for p in plan['allowed_cache_roots']]
                if not any(source.is_relative_to(p) for p in allowed):raise ValueError('Regenerable deletion outside reviewed cache roots')
            else:
                canonical=(workspace/entry['verified_duplicate_of']).resolve()
                if not canonical.is_file() or sha(canonical)!=entry['sha256']:raise ValueError('No verified retained duplicate')
            source.unlink()
        else:raise ValueError('Unsupported cleanup action')
        completed=dict(entry,completed=True);receipt.append(completed);log.write(json.dumps(completed,ensure_ascii=False)+'\n');log.flush()
    log.close()
    removed_empty=[];parents={Path(e['path']).parent for e in receipt}
    for relative in sorted(parents,key=lambda p:len(p.parts),reverse=True):
        directory=(workspace/relative).resolve()
        while directory!=workspace and directory.is_relative_to(workspace) and directory.exists() and not directory.is_symlink() and not directory.is_junction():
            try:directory.rmdir();removed_empty.append(str(directory.relative_to(workspace)));directory=directory.parent
            except OSError:break
    write(output/'cleanup_receipt.json',{'actions':receipt,'archive_manifest':{e['destination']:e['sha256'] for e in receipt if e['action']=='ARCHIVE'},'migration_manifest':{e['destination']:e['sha256'] for e in receipt if e['action']=='MIGRATE'},'deleted_files':sum(e['action']=='DELETE' for e in receipt),'archived_files':sum(e['action']=='ARCHIVE' for e in receipt),'migrated_files':sum(e['action']=='MIGRATE' for e in receipt),'removed_empty_directories':removed_empty,'disk_free_after_bytes':shutil.disk_usage(workspace).free})
    print('Cleanup actions',len(receipt))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['audit','apply']);parser.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3]);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.command=='audit':audit(args.workspace,args.output)
    else:apply(args.workspace,args.output)
