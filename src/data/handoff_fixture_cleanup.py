"""Remove only generated duplicate/synthetic validation payloads after successful checks."""
import argparse,shutil
from pathlib import Path
from handoff_audit import read,write,sha,walk

def empty(root,workspace):
    for path in sorted([p for p in root.rglob('*') if p.is_dir()],key=lambda p:len(p.parts),reverse=True)+[root]:
        resolved=path.resolve()
        if not resolved.is_relative_to(workspace) or path.is_symlink() or path.is_junction():raise ValueError('Unsafe generated directory')
        try:path.rmdir()
        except OSError:pass

def cleanup(repo,work,smoke_root,rebuild_root):
    if not read(work/'independent_smoke.json')['PASS'] or not read(work/'deterministic_rebuild.json')['PASS']:raise ValueError('Successful smoke/rebuild receipts required')
    if not read(repo/'data/handoff_validation/after_cleanup/verified_test_results.json')['PASS']:raise ValueError('Successful regression receipt required')
    if smoke_root.resolve()!=Path(read(work/'smoke_copy_inventory.json')['root']).resolve() or rebuild_root.resolve()!=Path(read(work/'deterministic_rebuild.json')['output']).resolve():raise ValueError('Fixture roots do not match successful run receipts')
    workspace=repo.parent.resolve();removed=[]
    for generated,canonical_root,kind in [(smoke_root,repo,'independent smoke copy'),(rebuild_root,repo/'data/knowledge_base_candidates/selected_candidate','deterministic rebuild copy')]:
        generated=generated.resolve()
        if generated in {workspace,repo.resolve()} or not generated.is_relative_to(workspace) or generated.is_relative_to(repo/'src') or generated.is_relative_to(repo/'data/knowledge_base_candidates') or generated.is_relative_to(workspace/'.local') or generated.is_relative_to(workspace/'.archive'):raise ValueError('Unsafe generated fixture root')
        for path in list(walk(generated)):
            target=path.resolve()
            if not target.is_relative_to(generated):raise ValueError('Generated fixture escapes root')
            relative=path.relative_to(generated);checksum=sha(path);retained=canonical_root/relative
            if relative.parts[0]=='.venv-kb':basis='fresh isolated test environment; reproducible with installed system Python'
            else:
                if not retained.is_file() or sha(retained)!=checksum:raise ValueError('Generated duplicate has no unchanged retained master: '+str(relative))
                basis='checksum-identical retained master '+str(retained.relative_to(workspace))
            removed.append({'path':str(path.relative_to(workspace)),'sha256':checksum,'bytes':path.stat().st_size,'reason':kind+'; '+basis});path.unlink()
        empty(generated,workspace)
    for label in ['before_cleanup','after_cleanup']:
        generated=repo/'data/handoff_validation'/label/'regression_verified/legacy'
        for path in list(walk(generated)):
            if not path.resolve().is_relative_to(generated.resolve()):raise ValueError('Synthetic output escape')
            removed.append({'path':str(path.relative_to(workspace)),'sha256':sha(path),'bytes':path.stat().st_size,'reason':'generated synthetic regression payload; successful receipt/logs and source fixtures retained'});path.unlink()
        empty(generated,workspace)
    write(work/'generated_fixture_cleanup.json',{'files':removed,'deleted_files':len(removed),'logical_bytes':sum(e['bytes'] for e in removed),'historical_artifacts_deleted':False})
    print('Generated duplicate/synthetic files removed',len(removed))

def archive_audit(repo,work):
    workspace=repo.parent;archive=workspace/'.archive/data_kb_handoff/final_audit'
    if archive.exists():raise FileExistsError('Preserve final audit archive')
    index={};sources=[(repo/'data/handoff_validation','validation'),(repo/'data/production_extraction/resource_preflight_probe','resource_preflight_probe')]
    for base,label in sources:
        for path in list(walk(base)):
            original=path.relative_to(workspace).as_posix();checksum=sha(path);target=archive/label/path.relative_to(base)
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise FileExistsError('Audit archive target already exists')
            shutil.move(str(path),str(target))
            if sha(target)!=checksum:raise ValueError('Audit archive checksum mismatch')
            index[original]={'path':target.relative_to(workspace).as_posix(),'sha256':checksum}
        empty(base,workspace)
    write(archive/'archive_manifest.json',index)
    write(repo/'data/handoff/audit_index.json',{'archive_root':'.archive/data_kb_handoff/final_audit','files':len(index),'archive_manifest_sha256':sha(archive/'archive_manifest.json'),'runtime_requires_archive':False,'knowledge_base_authorized':False})
    print('Detailed audit archived outside product',len(index),'files')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['fixtures','archive-audit']);p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2]);p.add_argument('--work',type=Path,required=True);p.add_argument('--smoke-root',type=Path);p.add_argument('--rebuild-root',type=Path);a=p.parse_args()
    if a.command=='fixtures':cleanup(a.repo,a.work,a.smoke_root,a.rebuild_root)
    else:archive_audit(a.repo,a.work)
