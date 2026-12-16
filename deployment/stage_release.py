"""Stage a verified internal runtime. Does not build, publish or authorize data."""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from src.core.model_policy import MODEL_SHA256, MODEL_REVISION, MODEL_SOURCE, verify_candidate_manifest
from src.data.kb_candidate.package import Candidate

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_ocr():
    manifest = json.loads((ROOT / "src/data/config/ocr.json").read_text(encoding="utf-8"))
    mismatches = [name for name, expected in manifest["algorithm_sources"].items()
                  if sha(ROOT / "src/data/ocr_pipeline" / name) != expected]
    if mismatches:
        raise ValueError("OCR frozen byte mismatch: " + ", ".join(mismatches))
    return len(manifest["algorithm_sources"])


def stage(model, license_file, backend_version, kb=None):
    model, license_file = Path(model).resolve(), Path(license_file).resolve()
    if not model.is_file() or sha(model) != MODEL_SHA256:
        raise ValueError("GGUF differs from pinned official Qwen3-4B artifact")
    license_text = license_file.read_text(encoding="utf-8")
    if "Apache License" not in license_text or "Version 2.0" not in license_text:
        raise ValueError("Provide the original Apache-2.0 license file")
    if not backend_version or any(c.isspace() for c in backend_version):
        raise ValueError("Provide exact tested llama-cpp-python version")
    count = verify_ocr()
    target = ROOT / "runtime"
    if target.exists():
        raise FileExistsError("Preserve existing runtime; use a fresh checkout")
    with tempfile.TemporaryDirectory(prefix=".axiom-stage-", dir=ROOT) as tmp:
        tmp = Path(tmp)
        work = tmp / "runtime"
        work.mkdir()
        if kb is None:
            sys.path.insert(0, str(ROOT / "src/data"))
            from handoff_transfer import unpack
            received = tmp / "received"
            unpack(ROOT / "data/data_kb_handoff.zip", received)
            kb = received / "data/knowledge_base_candidates/selected_candidate"
        source = Candidate(Path(kb), verify_index=True)
        shutil.copytree(source.root, work / "kb")
        Candidate(work / "kb", verify_index=True)
        filename = "Qwen3-4B-Q4_K_M.gguf"
        shutil.copyfile(model, work / filename)
        if sha(work / filename) != MODEL_SHA256:
            raise ValueError("Copied model checksum mismatch")
        shutil.copyfile(license_file, work / "MODEL-LICENSE.txt")
        manifest = {"active_model": "qwen3-4b-q4-k-m", "models": [{
            "id": "qwen3-4b-q4-k-m", "original_parameters": 4022468096,
            "original_parameters_label": "4,022,468,096 (calculated from official tied-embedding architecture)",
            "license": "Apache-2.0", "source_revision": MODEL_REVISION,
            "source_url": MODEL_SOURCE, "backend": "llama-cpp-python",
            "backend_version": backend_version, "offline_only": True,
            "sha256": MODEL_SHA256, "local_path": "runtime/" + filename
        }]}
        (work / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        verify_candidate_manifest(work / "manifest.json", check_backend=False)
        (work / "STAGING.json").write_text(json.dumps({
            "ocr_algorithm_hashes_verified": count, "model_sha256": MODEL_SHA256,
            "kb_candidate_id": source.manifest["candidate_id"],
            "kb_authorization": source.manifest["knowledge_base_authorized"],
            "status": "INTERNAL_CANDIDATE_ONLY", "external_distribution_approved": False,
        }, indent=2), encoding="utf-8")
        work.rename(target)
    print("Internal candidate staged; not authorized for external publication or competition release.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--model-license", required=True, type=Path)
    p.add_argument("--backend-version", required=True)
    p.add_argument("--kb", type=Path)
    a = p.parse_args()
    stage(a.model, a.model_license, a.backend_version, a.kb)
