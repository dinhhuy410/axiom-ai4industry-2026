# Build only after staging verified artifacts and Linux-compatible wheels.
# BASE_IMAGE must be a pre-pulled digest approved for the target architecture.
ARG BASE_IMAGE
FROM ${BASE_IMAGE} AS deps
COPY deployment/wheels/ /wheels/
COPY deployment/requirements.lock /requirements.lock
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-index --find-links=/wheels --require-hashes -r /requirements.lock
FROM ${BASE_IMAGE}
WORKDIR /opt/axiom
COPY --from=deps /opt/venv /opt/venv
COPY src/core/ src/core/
COPY src/retrieval/ src/retrieval/
COPY src/inference/ src/inference/
COPY src/data/kb_candidate/ src/data/kb_candidate/
COPY runtime/ runtime/
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/opt/axiom PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 AXIOM_KB=/opt/axiom/runtime/kb AXIOM_MANIFEST=/opt/axiom/runtime/manifest.json AXIOM_GPU_LAYERS=0
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=4s --start-period=150s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=3).close()"]
CMD ["python","-m","uvicorn","src.core.web:app","--host","0.0.0.0","--port","8000","--workers","1","--limit-concurrency","4","--timeout-keep-alive","5"]
