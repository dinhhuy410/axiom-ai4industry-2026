"""Opt-in CPU tuning; unset variables preserve the backend's original defaults."""
import os

def llama_cpu_kwargs(environ=None):
    env = os.environ if environ is None else environ
    result = {}
    for key, arg, upper in (
        ("AXIOM_CPU_THREADS", "n_threads", 256),
        ("AXIOM_BATCH_THREADS", "n_threads_batch", 256),
        ("AXIOM_BATCH_SIZE", "n_batch", 4096),
    ):
        if key not in env:
            continue
        try:
            n = int(env[key])
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be an integer in 1..{upper}") from None
        if not 1 <= n <= upper:
            raise ValueError(f"{key} must be an integer in 1..{upper}")
        result[arg] = n
    return result
