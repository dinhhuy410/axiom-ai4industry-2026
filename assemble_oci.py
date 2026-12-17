"""Complete a local single-platform build on the staging disk with no registry."""
import hashlib,io,json,os,tarfile
from pathlib import Path

stage=Path(os.environ["STAGE"])
tag=os.environ["AXIOM_IMAGE"]
assert tag=="axiom:local-16b"
assert not (stage/"candidate.oci.tar").exists()
def hashfile(p):
    with p.open("rb") as f:
        return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()
def path(d):
    return "blobs/"+d["digest"].replace(":","/")
def read(d):
    data=source.extractfile(path(d)).read()
    assert "sha256:"+hashlib.sha256(data).hexdigest()==d["digest"]
    return json.loads(data)
def store(name,data):
    t=tarfile.TarInfo(name)
    t.size=len(data)
    target.addfile(t,io.BytesIO(data))
def encode(obj):
    return json.dumps(obj,separators=(",",":")).encode()
def writeblob(obj,kind):
    data=encode(obj)
    d=dict(mediaType=kind,digest="sha256:"+hashlib.sha256(data).hexdigest(),size=len(data))
    store(path(d),data)
    return d
model=stage/"model.tar.gz"
expected=(Path("evidence/B/layer.txt").read_text(encoding="utf-8-sig").splitlines())
assert len(expected)==2
modeldesc=dict(mediaType="application/vnd.oci.image.layer.v1.tar+gzip",size=model.stat().st_size,digest=hashfile(model))
diff=hashfile(stage/"model.tar")
assert diff.endswith(expected[0].split()[-1]) and modeldesc["digest"].endswith(expected[1].split()[-1])
with tarfile.open(stage/"packaged.tar","r") as source,tarfile.open(stage/"candidate.oci.tar","x") as target:
    index=json.load(source.extractfile("index.json"))
    descriptor,=index["manifests"]
    manifest=read(descriptor)
    cfg=read(manifest["config"])
    assert (cfg["os"],cfg["architecture"])==("linux","amd64")
    assert cfg["config"]["User"]=="10001:10001"
    assert cfg["config"]["Cmd"]==["python","-B","web.py"]
    for layer in manifest["layers"]:
        target.addfile(source.getmember(path(layer)),source.extractfile(path(layer)))
    member=tarfile.TarInfo(path(modeldesc))
    member.size=model.stat().st_size
    with model.open("rb") as stream:
        target.addfile(member,stream)
    cfg["rootfs"]["diff_ids"].append(diff)
    cfg["history"].append({"created_by":"COPY verified Qwen3-4B-Q4_K_M.gguf /app/model.gguf"})
    manifest["layers"].append(modeldesc)
    manifest["config"]=writeblob(cfg,manifest["config"]["mediaType"])
    new=writeblob(manifest,descriptor["mediaType"])
    new["annotations"]={"io.containerd.image.name":"docker.io/library/"+tag,"org.opencontainers.image.ref.name":tag}
    index["manifests"]=[new]
    store("index.json",encode(index))
    store("oci-layout",b'{"imageLayoutVersion":"1.0.0"}')
    print("image",tag,"manifest",new["digest"],"config",manifest["config"]["digest"],flush=True)
print(hashfile(stage/"candidate.oci.tar"),flush=True)
