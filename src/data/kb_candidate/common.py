"""Deterministic serialization and local artifact boundaries."""
import hashlib,json,re,unicodedata
from pathlib import Path

SCHEMA='source_bound_kb_candidate_v1'
LENGTH_ID='unicode_word_and_punctuation_estimator_v1'
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(value):return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()
def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def lines(path):
    with Path(path).open(encoding='utf-8') as f:return [json.loads(l) for l in f if l.strip()]
def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8',newline='\n') as f:f.write(canonical(value)+'\n')
def write_lines(path,values):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8',newline='\n') as f:
        for value in values:f.write(canonical(value)+'\n')
def length(text):return len(re.findall(r'\w+|[^\w\s]',text or '',re.UNICODE))
def inventory(root):return {p.relative_to(root).as_posix():file_sha(p) for p in sorted(Path(root).rglob('*')) if p.is_file()}
def verify_files(root,files):
    for name,expected in files.items():
        p=(Path(root)/name).resolve()
        if not p.is_relative_to(Path(root).resolve()) or file_sha(p)!=expected:raise ValueError('Artifact checksum/path mismatch: '+name)
    return True
def portable_image(page,sha):return {'resource_id':'source_image:'+sha,'resource_kind':'production_source_image','sha256':sha,'pdf_page':page}
