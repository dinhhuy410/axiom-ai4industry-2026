"""Build or unpack one checksum-verified Data/KB delivery package."""
import argparse,json,zipfile
from pathlib import Path
from kb_candidate.common import file_sha as sha,read

def pack(root,manifest_path,output):
    manifest=read(manifest_path);manifest_name=manifest_path.resolve().relative_to(root.resolve()).as_posix();files=dict(manifest['files']);files[manifest_name]=sha(manifest_path)
    if output.exists():raise FileExistsError('Use a new delivery package path')
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for relative,checksum in sorted(files.items()):
            source=(root/relative).resolve()
            if not source.is_relative_to(root.resolve()) or sha(source)!=checksum:raise ValueError('Delivery input changed or escapes product')
            archive.write(source,relative)
    print(json.dumps({'path':str(output),'sha256':sha(output),'files':len(files),'bytes':output.stat().st_size}))

def unpack(package,destination):
    if destination.exists():raise FileExistsError('Extract into a fresh root, then transfer verified files into the repository')
    destination.mkdir(parents=True)
    with zipfile.ZipFile(package) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate delivery members')
        for member in archive.infolist():
            target=(destination/member.filename).resolve()
            if member.is_dir() or not target.is_relative_to(destination.resolve()) or '\\' in member.filename or member.file_size>512*1024**2:raise ValueError('Unsafe delivery member')
        archive.extractall(destination)
    from kb_handoff import verify_delivery
    result=verify_delivery(destination,destination/'data/handoff/delivery_manifest.json');print(json.dumps(result))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['pack','unpack']);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]);p.add_argument('--manifest',type=Path,default=Path('data/handoff/delivery_manifest.json'));p.add_argument('--output',type=Path,required=True);p.add_argument('--package',type=Path);a=p.parse_args()
    if a.command=='pack':pack(a.root,a.manifest if a.manifest.is_absolute() else a.root/a.manifest,a.output)
    elif a.package is None:p.error('--package is required for unpack')
    else:unpack(a.package,a.output)
