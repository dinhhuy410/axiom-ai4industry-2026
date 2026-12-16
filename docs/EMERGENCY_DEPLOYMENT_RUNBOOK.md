# Emergency deployment runbook (candidate, not release)

BTC messages 15–16 Dec: system update by 12:00 17 Dec; one prebuilt image and one service, pull-only Compose, tunnel-net and assigned alias/port. Initial submission late; acceptance pending. Competition check-in 07:00–07:30 18 Dec. No final model promotion or external publication approved.

## 1. Private checkout and verification

```powershell
git fetch origin feat/emergency-integration-2026-12-16
git worktree add -b work/emergency-local ../axiom-emergency origin/feat/emergency-integration-2026-12-16
cd ../axiom-emergency
python -B -m unittest discover -s tests -p "test_*.py" -v
```

Use Python 3.12. Install FastAPI, uvicorn, httpx for web tests in separate environment. Tests with synthetic workers are NOT GGUF results. Do not modify existing Windows baseline venv. Review failures before proceeding.

## 2. Stage local, exact artifacts

Official Qwen3-4B GGUF Q4_K_M pinned revision bc640142c66e1fdd12af0bd68f40445458f3869b SHA256 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5, Apache-2.0, model card 4.0B. Verify local file against publisher; use original license file. The old 3B manifest remains historical and is NOT used. Stage requires actual tested backend version.

```powershell
python -m deployment.stage_release --model "PATH_TO_EXISTING_GGUF" --model-license "PATH_TO_ORIGINAL_LICENSE" --backend-version "EXACT_TESTED_VERSION"
python -m uvicorn src.core.web:app --host 127.0.0.1 --port 8000 --workers 1
```

Stage verifies frozen OCR hashes, unpacks existing private KB handoff into temporary directory, verifies Candidate index/manifest, copies only selected candidate and GGUF, verifies copied hashes. It does not establish corpus distribution permission. Runtime staging remains ignored by Git. Retain evaluation labels outside runtime. No automatic backup model switching.

### Evaluation with the warm web service (not included in Docker image)

From a separate evaluation directory/environment with the repository available, use Tùng's harness and the loopback-only adapter:

```powershell
python -m src.evaluation run -q "UNLABELLED_DEV.jsonl" -l "EVAL_ONLY_LABELS.jsonl" -r src.evaluation.live_runner:answer_v2 --timeout 65 --name emergency-web
```

Use the original and permuted public dev sets separately; do not confuse synthetic repository fixtures with BTC Sample. True/false clipboard has no labels, so semantic mapping is tested rather than model label-order permutation; direct Contract v2 CLI is required for that ablation. No label data is transmitted to the server. Record actual server/client timing. The harness timeout is not a replacement for Supervisor cancellation.

## 3. Build internally, then verify before distribution

Prepare wheelhouse under deployment/wheels for Linux target (not Windows wheels), containing compatible llama-cpp-python wheel, FastAPI/uvicorn and all transitive deps. Use separately tested target CPU/GPU backend, exact version; do not assume Windows backend compatibility. Stage original package licenses as appropriate. Pre-pull Python 3.12 base by its verified digest, record architecture. Run:

```powershell
python -m deployment.lock_wheels
docker build --network none --build-arg BASE_IMAGE="PINNED_BASE_IMAGE@sha256:DIGEST" -t axiom-internal:rc .
docker run --rm --network none -d --name axiom-offline axiom-internal:rc
docker exec axiom-offline python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=5).read())"
docker exec axiom-offline python -c "import json,urllib.request; d=json.dumps({'id':'offline-smoke','text':'Câu hỏi (đúng hay sai?): Mạng truyền thông công nghiệp sử dụng truyền bit nối tiếp.'}).encode(); print(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/answer',data=d,headers={'Content-Type':'application/json'}),timeout=65).read())"
docker stop axiom-offline
```

Allow warm-up and retry readiness check; record actual timings. Synthetic smoke is not a full benchmark. Test all three formats and public dev original/permuted; record true end-to-end latency from browser. Test worker timeout, error and recovery. Target container with `--network none` verifies no external network for smoke; BTC network needs inbound tunnel; ask BTC to enforce/verify outbound denial while preserving inbound. Two independent restore checks. No automatic OS firewall changes. No cloud AI or internet inference.

## 4. Pull-only compose after approval

Do NOT push/publish the image until Huy confirms corpus/model redistribution permissions and registry access for BTC. The KB candidate still has authorization=false. Production gate remains NO-GO until compliance, tests and peer review. Once authorization is obtained, use private registry, immutable digest and BTC-approved credentials. Render a final Compose file with actual team values:

```powershell
python -m deployment.render_compose --image "APPROVED_REGISTRY/AXIOM@sha256:ACTUAL_DIGEST" --port ACTUAL_BTC_PORT --alias ACTUAL_BTC_ALIAS
docker compose -f docker-compose.yml config
```

The generated file has one service, no build section, no unresolved environment placeholder, external tunnel-net. Do not use another team's port/alias. GPU flag only after actual GPU runtime verification. Do not publish secrets or public corpus. Save BTC receipt and exact digest.

## Known limitations

This branch modifies the 62D7 design: HTTP single-turn replaces unbounded stream receiver; CLI rag mode writes archival arrays only, no stream protocol. Browser rejects stale/late response independently. OS cleanup and transport are not proven hard real-time. Context renderer and decorated parser changed; re-run accuracy and permutation. RET-01 quality remains open; no targeted hardcoding. Q49 p95 target 20s not yet met. Model/KB artifact and Docker test not run by AI here. Peer/advisor review and final authorization pending.
