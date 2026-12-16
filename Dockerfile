FROM python:3.12-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake ninja-build git
COPY web-requirements.txt /tmp/requirements.txt
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_CUDA=OFF" CMAKE_BUILD_PARALLEL_LEVEL=3
RUN python -m pip wheel --no-cache-dir --wheel-dir=/wheels -r /tmp/requirements.txt

FROM python:3.12-slim AS backend
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY web-requirements.txt .
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels python -m pip install --no-index --find-links=/wheels -r web-requirements.txt
ENV AXIOM_THREADS=6 OMP_WAIT_POLICY=PASSIVE OPENBLAS_NUM_THREADS=1
ENV AXIOM_HOST=0.0.0.0 PORT=8000 RAG_KB=/app/kb RAG_MANIFEST=/app/model.json PYTHONUTF8=1
COPY src/ src/
COPY index.html web.py btc.py model.json ./
FROM backend AS packaged
COPY --from=kbdata / /app/kb/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --start-period=90s --timeout=4s --interval=15s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"]
CMD ["python","-B","web.py"]

FROM packaged AS candidate
COPY --from=weights --chmod=444 /Qwen3-4B-Q4_K_M.gguf /app/model.gguf
