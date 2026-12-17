"""Fail before serving if the native loader cannot prove CUDA offload."""

import os
import re
import sys
import tempfile
from contextlib import contextmanager


def verify_offload(log):
    memory = re.search(r"CUDA\d+\s+model buffer size\s*=\s*([\d.]+)\s*MiB", log)
    layers = re.search(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU", log)
    if not memory or float(memory[1]) <= 0 or not layers:
        raise RuntimeError("No CUDA model buffer or offload report")
    actual, total = map(int, layers.groups())
    if not 0 < actual <= total:
        raise RuntimeError("No valid GPU layers")
    return actual, total


@contextmanager
def capture_loader():
    # This runs only at initialization in a dedicated inference worker.
    with tempfile.TemporaryFile() as trace:
        sys.stderr.flush()
        saved = os.dup(2)
        try:
            os.dup2(trace.fileno(), 2)
            yield trace
        finally:
            sys.stderr.flush()
            os.dup2(saved, 2)
            os.close(saved)


def cuda_count():
    import ctypes

    runtime = ctypes.CDLL("libcudart.so.12")
    n = ctypes.c_int()
    if runtime.cudaGetDeviceCount(ctypes.byref(n)) != 0:
        raise RuntimeError("CUDA driver/runtime unavailable")
    return n.value


def load_cuda(loader):
    from llama_cpp import llama_supports_gpu_offload

    if not llama_supports_gpu_offload():
        raise RuntimeError("llama.cpp does not support GPU offload")
    if loader.n_gpu_layers != -1 or cuda_count() != 1:
        raise RuntimeError(
            "Require all layers requested on exactly one visible CUDA device"
        )
    with capture_loader() as trace:
        model = loader.load()
        trace.seek(0)
        actual, total = verify_offload(trace.read().decode(errors="replace"))
    model.verbose = False
    print(f"AXIOM_CUDA worker={os.getpid()} layers={actual}/{total}", flush=True)
    return model
