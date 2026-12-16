"""Pinned official Qwen3-4B candidate. Not release authorization."""
import importlib.metadata
from src.inference.local_llm import load_manifest

MODEL_SHA256 = "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
MODEL_REVISION = "bc640142c66e1fdd12af0bd68f40445458f3869b"
MODEL_SOURCE = "https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/" + MODEL_REVISION + "/Qwen3-4B-Q4_K_M.gguf"


def verify_candidate_manifest(path, check_backend=True):
    model = load_manifest(path)
    required = {
        "id": "qwen3-4b-q4-k-m",
        "original_parameters": 4022468096,
        "license": "Apache-2.0",
        "sha256": MODEL_SHA256,
        "source_revision": MODEL_REVISION,
        "source_url": MODEL_SOURCE,
        "offline_only": True,
    }
    for key, value in required.items():
        if model.get(key) != value:
            raise RuntimeError("Unapproved candidate manifest field: " + key)
    if check_backend and importlib.metadata.version("llama-cpp-python") != model.get("backend_version"):
        raise RuntimeError("Backend version does not match staged manifest")
    return model
