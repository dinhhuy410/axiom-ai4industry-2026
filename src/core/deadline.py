"""One warm process per supervisor, for sequential, trusted local requests.

Use a picklable factory returning service(question, budget). The service
owns retrieval, context, answer and retries. TimeoutError is out-of-band:
it never fabricates a v1 or v2 prediction. Use a context manager for cleanup.
"""

import math
import multiprocessing as mp
import pickle
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .runner import run_inference_v2


@dataclass(frozen=True)
class Budget:
    end: float

    def remaining(self):
        return max(0.0, self.end - time.monotonic())


def _worker(pipe):
    try:
        # Receive application data only after the process can be terminated.
        factory = pipe.recv()
        service = factory()
        pipe.send(("ready", None))
        while True:
            question, budget = pipe.recv()
            started = time.monotonic()
            result = service(question, budget)
            elapsed = round((time.monotonic() - started) * 1000, 3)
            pipe.send(("result", (result, elapsed)))
    except TimeoutError as exc:
        pipe.send(("timeout", str(exc)))
    except ValueError as exc:
        pipe.send(("invalid", str(exc)))
    except OSError as exc:
        pipe.send(("os_error", str(exc)))
    except EOFError:
        return
    except (RuntimeError, TypeError, AttributeError, pickle.PickleError) as exc:
        pipe.send(("error", repr(exc)))
    finally:
        pipe.close()


def _send(pipe, inbox, request):
    try:
        pipe.send(request)
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        RuntimeError,
        pickle.PickleError,
    ) as exc:
        inbox.put(("error", repr(exc)))


def _read(pipe, inbox):
    try:
        while True:
            inbox.put(pipe.recv())
    except (
        EOFError,
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        ImportError,
        pickle.PickleError,
    ) as exc:
        inbox.put(("error", f"worker stopped: {exc!r}"))


def _stop(proc):
    if proc.is_alive():
        proc.terminate()
    proc.join(0.25)
    if proc.is_alive():
        proc.kill()
        proc.join(0.75)
    if proc.is_alive():
        raise RuntimeError("worker termination unconfirmed")
    proc.close()


class Supervisor:
    """Prewarm on entry; after failure, restart within the next request's budget.

    Cleanup can add up to one second of join waits. A stalled serialization
    thread cannot run inference or send results into a replacement worker.
    """

    def __init__(self, factory):
        self.factory = factory
        self.proc = None

    @property
    def pid(self):
        return self.proc.pid if self.proc and self.proc.is_alive() else None

    def _wait(self, expected, budget):
        try:
            kind, data = self.inbox.get(timeout=budget.remaining())
        except queue.Empty:
            raise TimeoutError("worker deadline exceeded") from None
        if not budget.remaining():
            raise TimeoutError("late result discarded")
        if kind == "timeout":
            raise TimeoutError(data)
        if kind == "invalid":
            raise ValueError(data)
        if kind == "os_error":
            raise OSError(data)
        if kind != expected:
            raise RuntimeError(data)
        return data

    def _start(self, budget):
        ctx = mp.get_context("spawn")
        parent, child = ctx.Pipe()
        self.inbox = queue.Queue()
        proc = ctx.Process(target=_worker, args=(child,), daemon=True)
        # OS process creation may stall. Transfer ownership only if
        # the caller is still waiting. Otherwise the launcher reaps the child.
        lock = threading.Lock()
        started = threading.Event()
        cancelled = False
        error = None

        def launch():
            nonlocal error
            try:
                proc.start()
            except (
                OSError,
                RuntimeError,
                ValueError,
                TypeError,
                pickle.PickleError,
            ) as exc:
                error = exc
            finally:
                child.close()
            with lock:
                if not cancelled:
                    started.set()
                    return
            if error is None:
                _stop(proc)

        try:
            threading.Thread(target=launch, daemon=True).start()
            started.wait(budget.remaining())
            with lock:
                if not started.is_set():
                    cancelled = True
                    raise TimeoutError("worker spawn deadline exceeded")
            if error is not None:
                raise error
        except BaseException:
            parent.close()
            raise
        self.pipe = parent
        self.proc = proc
        threading.Thread(
            target=_read, args=(self.pipe, self.inbox), daemon=True
        ).start()
        self._dispatch(self.factory)
        self._wait("ready", budget)

    def _dispatch(self, request):
        # The thread only sees this worker's pipe and inbox, even after a restart.
        threading.Thread(
            target=_send, args=(self.pipe, self.inbox, request), daemon=True
        ).start()

    def run(self, question, seconds=60):
        if (
            type(seconds) not in (int, float)
            or not math.isfinite(seconds)
            or seconds <= 0
        ):
            raise ValueError("positive finite budget required")
        self.worker_ms = None
        self.cleanup_ms = 0.0
        budget = Budget(time.monotonic() + seconds)
        try:
            if not self.pid:
                self.close()
                self._start(budget)
            self._dispatch((question, budget))
            result, self.worker_ms = self._wait("result", budget)
            return result
        except BaseException:
            started = time.monotonic()
            try:
                self.close()
            finally:
                self.cleanup_ms = round((time.monotonic() - started) * 1000, 3)
            raise

    def close(self):
        p = self.proc
        if p is None:
            return
        _stop(p)
        self.pipe.close()
        self.proc = None

    def __enter__(self):
        if self.proc is not None:
            raise RuntimeError("worker already started")
        try:
            self._start(Budget(time.monotonic() + 60))
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *args):
        self.close()


class LimitedClient:
    """Each question gets one wrapper. Supervisor enforces the absolute cutoff."""

    def __init__(self, client, budget, reserve=2):
        if not math.isfinite(reserve) or reserve < 0:
            raise ValueError("retry reserve must be finite and non-negative")
        self.client = client
        self.budget = budget
        self.reserve = reserve
        self.attempts = 0
        self.denied = False

    def create_chat_completion(self, **kwargs):
        if self.budget.remaining() <= (self.reserve if self.attempts else 0):
            self.denied = True
            raise TimeoutError("insufficient remaining time")
        self.attempts += 1
        return self.client.create_chat_completion(**kwargs)


@dataclass
class V2Service:
    """Construct inside the worker with a warm model and retrieval adapter.

    answer_for(client) returns a native v2 answer callable. The runner retains
    its existing per-question checks. Batch ID preflight remains the caller's
    responsibility when dispatching individual questions.
    """

    retrieve: Callable
    answer_for: Callable
    model: object
    top_k: int
    retry_reserve: float = 2

    def __call__(self, question, budget):
        client = LimitedClient(self.model, budget, self.retry_reserve)

        def answer(q, evidence):
            return self.answer_for(client)(q, evidence)

        (prediction,) = run_inference_v2(
            [question], retrieve=self.retrieve, answer=answer, top_k=self.top_k
        )
        # Native Answer can wrap a refused retry in RuntimeError, which the
        # runner maps to INFERENCE_ERROR. Keep the deadline signal explicit.
        if client.denied:
            raise TimeoutError("retry budget exhausted")
        return prediction
