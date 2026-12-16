# Performance safe v1 — internal candidate, not release

Baseline B0: debd6ad4db8687fe380e5e6e3142be3e728f97b2. Huy reported Windows 16/16 regression, 4/4 smoke, 33/27/26/30 s, mean 29 s. No representative holdout or target hardware result yet. Keep baseline worktree intact. Do not import unrelated release branch or overwrite model/KB.

## Windows A/B
Use a separate worktree. Do not run two GGUF services concurrently. First benchmark the already running baseline on 8000 using the evaluation-only script in this worktree. Keep official sample questions and red-marked labels in a separate private eval directory, not in Git, runtime, KB or Docker. Use both original/permuted; TF is a semantic repeat. Actual labels never sent to API. Report server/client times, exact-match across all rows, failures, evidence presence (not relevance), per type, p95 nearest rank. No tuning on holdout.

Set PYTHONPATH to the existing .web-deps; reuse the exact verified Python 3.12.6 / llama-cpp-python 0.3.18. For candidate serving, set AXIOM_KB to the existing absolute runtime/kb and AXIOM_MANIFEST to the existing manifest. The manifest's model path is relative to CWD, so **run uvicorn from baseline directory using --app-dir <candidate>** only if import resolution is confirmed; preferred: stage a fresh candidate runtime with existing GGUF and license and run from candidate root. Never alter baseline manifest. Stop B0 via Ctrl+C before starting candidate. Use fresh process for each CPU config. Default variables absent preserves B0 loader kwargs. AXIOM_PROFILE=1 enables numeric timing output only. AXIOM_CPU_THREADS, AXIOM_BATCH_THREADS, AXIOM_BATCH_SIZE are optional positive bounded integers; invalid values fail rather than silently changing configuration. Start with default profiling, then 6/12, 8/16, 12/22 threads if capacity permits. Keep GPU layers=0, same model/KB/top-k/context/prompt. No context or parser changes in this slice.

Example from candidate directory:
```powershell
& $py -m src.evaluation.perf_benchmark --questions E:\axiom-eval\axiom_btc_sample_questions.jsonl --labels E:\axiom-eval\axiom_btc_sample_labels.jsonl --name B0 --server-commit debd6ad4db8687fe380e5e6e3142be3e728f97b2 --config "CPU defaults, Ultra 7 155H" --output E:\axiom-eval\B0.json
```
The command benchmarks the **already running** loopback service, not the source in the evaluation worktree. The operator declares the server commit/config. Use a distinct report path for each candidate. Profiling adds numeric response fields only when enabled; llm_call_ms includes prompt evaluation and generation, not a separate native prefill/decode metric. Record OS/power mode, exact hardware, model hash, candidate id and temperature/thermal conditions. No evidence text or prompt logging. If one config fails, revert to B0 by stopping candidate and restarting original server.

## Promotion gate
No source-only test proves GGUF performance. Select only with reviewed dev comparison and locked holdout, same model/KB, valid formats, no regression, verified provenance, offline and Docker cold-start, two independent reviewers, BTC authorization and Huy approval. Current KB authorization false. Do not publish or merge. Pending model target benchmark and capacity/mentor review.
