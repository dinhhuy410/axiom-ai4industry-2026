"""Explicit paths, canonical identities and append-only artifact writing."""
import hashlib,json,os
from pathlib import Path

def read_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def canonical(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def stable_id(source,page,kind,key):return kind+'_'+canonical([source,page,kind,key])[:20]

class Store:
    def __init__(self,root):self.root=Path(root).resolve()
    def path(self,relative):
        path=(self.root/relative).resolve()
        if not path.is_relative_to(self.root):raise ValueError('Output path escapes explicit root')
        path.parent.mkdir(parents=True,exist_ok=True);return path
    def json(self,relative,value):
        p=self.path(relative)
        with p.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
        return p
    def text(self,relative,value):
        p=self.path(relative)
        with p.open('x',encoding='utf-8') as stream:stream.write(value)
        return p
    def files(self):return {str(p.relative_to(self.root)):sha(p) for p in self.root.rglob('*') if p.is_file()}

def install_guard(root,policy=None,evaluation_files=()):
    import sys
    root=Path(root).resolve();policy=policy or {};allowed={str(Path(p).resolve()).casefold() for p in evaluation_files}
    forbidden={str(Path(p).resolve()).casefold() for p in policy.get('denied_images',[])}
    annotation_roots=[Path(p).resolve() for p in policy.get('annotation_roots',[])]
    events=[]
    def audit(event,args):
        if event=='open' and not isinstance(args[0],int):
            path,mode,flags=args;p=Path(path).resolve()
            write=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)
            if write and not p.is_relative_to(root):raise PermissionError('Write outside explicit output root')
            if not write and (str(p).casefold() in forbidden or any(p.is_relative_to(a) for a in annotation_roots)) and str(p).casefold() not in allowed:
                events.append({'event':'blocked_reference_read','path':str(p)});raise PermissionError('Reference or isolated source is unavailable to this stage')
        elif event in {'os.remove','os.rmdir','os.mkdir','os.rename','os.replace','os.utime','os.chmod','os.chown','os.truncate'}:
            targets=args[:2] if event in {'os.rename','os.replace'} else args[:1]
            if any(not Path(p).resolve().is_relative_to(root) for p in targets if isinstance(p,(str,bytes,os.PathLike))):raise PermissionError('Mutation outside output root')
        elif event in {'socket.connect','socket.connect_ex','socket.getaddrinfo'}:raise PermissionError('External network disabled')
    sys.addaudithook(audit);return events
