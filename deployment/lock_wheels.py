"""Lock an already prepared Linux-compatible wheelhouse; no network access."""
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build_lock(wheels, output):
    packages = {}
    for p in sorted(Path(wheels).glob("*.whl")):
        parts = p.name[:-4].split("-")
        if len(parts) < 5 or not (parts[-1] == "any" or "linux" in parts[-1]):
            raise ValueError("Not a Linux/portable wheel: " + p.name)
        name = re.sub(r"[-_.]+", "-", parts[0]).lower()
        version = parts[1]
        if name in packages:
            raise ValueError("Stage exactly one wheel per package: " + name)
        with p.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        packages[name] = f"{name}=={version} --hash=sha256:{digest}"
    missing = {"llama-cpp-python", "fastapi", "uvicorn"} - packages.keys()
    if missing:
        raise ValueError("Missing required wheels: " + ", ".join(sorted(missing)))
    output = Path(output)
    with output.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(packages[k] for k in sorted(packages)) + "\n")
    return len(packages)


if __name__ == "__main__":
    print("Locked", build_lock(ROOT / "wheels", ROOT / "requirements.lock"), "packages")
