"""Render one pull-only service with concrete BTC values (no .env required)."""
import argparse
import json
import re
from pathlib import Path


def compose_text(image, port, alias, gpu_layers=0):
    if not re.fullmatch(r"[a-zA-Z0-9._:/-]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("Image must use an immutable registry digest")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid BTC-assigned host port")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", alias):
        raise ValueError("Invalid BTC network alias")
    if type(gpu_layers) is not int or gpu_layers < 0:
        raise ValueError("GPU layers must be nonnegative")
    gpu = ""
    if gpu_layers:
        gpu = """    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
"""
    return f"""services:
  axiom:
    image: {json.dumps(image)}
    restart: unless-stopped
    ports:
      - "{port}:8000"
    environment:
      AXIOM_GPU_LAYERS: "{gpu_layers}"
    networks:
      default: {{}}
      tunnel-net:
        aliases:
          - {json.dumps(alias)}
    read_only: true
    tmpfs:
      - /tmp
    security_opt:
      - no-new-privileges:true
{gpu}networks:
  tunnel-net:
    external: true
    name: tunnel-net
"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", required=True)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--alias", required=True)
    p.add_argument("--gpu-layers", type=int, default=0)
    p.add_argument("--output", type=Path, default=Path("docker-compose.yml"))
    a = p.parse_args()
    with a.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(compose_text(a.image, a.port, a.alias, a.gpu_layers))
