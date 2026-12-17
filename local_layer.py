"""Create private, reproducible OCI model layer outside the source tree."""
import gzip, tarfile, os, json, hashlib
from pathlib import Path
stage=Path(os.environ["STAGE"])
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
model=Path(json.loads(Path(os.environ["RAG_MANIFEST"]).read_text(encoding="utf8"))["models"][0]["local_path"])
assert sha(model)==json.loads(Path("model.json").read_text(encoding="utf8"))["models"][0]["sha256"]
raw=stage/"model.tar"
with tarfile.open(raw,"w",format=tarfile.USTAR_FORMAT) as tar, model.open("rb") as f:
    info=tarfile.TarInfo("app/model.gguf")
    info.mode=0o444
    info.size=model.stat().st_size
    tar.addfile(info,f)
print("model layer",sha(raw),flush=True)
import shutil
with raw.open("rb") as src,gzip.GzipFile(filename=str(raw)+".gz",mode="wb",compresslevel=1,mtime=0) as dest:
    shutil.copyfileobj(src,dest,2**20)
print("compressed",sha(stage/"model.tar.gz"))
