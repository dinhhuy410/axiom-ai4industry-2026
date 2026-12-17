"""Read-only remote verification of an already pushed, private single-platform tag."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


def build_identity(meta, image):
    config = meta["containerimage.config.digest"]
    desc = meta.get("containerimage.descriptor", {})
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", config):
        raise ValueError("Invalid build config")
    if image != config and not (
        re.fullmatch(r"sha256:[a-f0-9]{64}", image)
        and image == desc.get("digest") == meta.get("containerimage.digest")
        and desc.get("mediaType")
        in {
            "application/vnd.oci.image.manifest.v1+json",
            "application/vnd.docker.distribution.manifest.v2+json",
        }
    ):
        raise ValueError("Running image not linked to build config")
    return config


def verified_digest(raw, config, digest):
    if (
        not re.fullmatch(r"sha256:[a-f0-9]{64}", config)
        or "sha256:" + hashlib.sha256(raw).hexdigest() != digest
    ):
        raise ValueError("Invalid digest or registry bytes")
    m = json.loads(raw)
    if (
        m.get("schemaVersion") != 2
        or not m.get("layers")
        or m.get("config", {}).get("digest") != config
    ):
        raise ValueError("Expected a matching single image manifest")
    return digest


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    metadata = json.loads((path / "build.json").read_bytes())
    config = build_identity(metadata, (path / "image-id").read_text().strip())
    evidence = json.loads((path / "run.json").read_bytes())
    if (
        evidence["image_id"] != (path / "image-id").read_text().strip()
        or evidence["config"] != config
        or evidence["kit"]
        != hashlib.sha256(Path("SHA256SUMS").read_bytes()).hexdigest()
    ):
        raise ValueError("Build, run and kit differ")
    base = "docker.io/dinhhuy04/axiom-ai4industry-2026"
    ref = base + ":gpu-v2-hf-" + config[7:19]
    cmd = ["docker", "buildx", "imagetools", "inspect"]
    text = subprocess.check_output(cmd + [ref], text=True)
    digest = re.search(
        r"^Digest:\s+(sha256:[a-f0-9]{64})\s*$", text, re.MULTILINE
    ).group(1)
    raw = subprocess.check_output(cmd + ["--raw", base + "@" + digest])
    if raw.endswith(b"\n") and "sha256:" + hashlib.sha256(raw).hexdigest() != digest:
        raw = raw[:-1]
    verified_digest(raw, config, digest)
    src = Path("compose.yaml").read_text()
    final = src.replace(
        "${AXIOM_GPU_IMAGE:?registry verification required}", base + "@" + digest
    )
    if final == src:
        raise ValueError("Template changed")
    subprocess.run(
        ["docker", "compose", "-f", "-", "config", "-q"],
        input=final.encode(),
        check=True,
    )
    (path / "registry-manifest.json").write_bytes(raw)
    with (path / "compose.verified.yaml").open("x", encoding="utf8") as f:
        f.write(final)
    print(ref, digest)
