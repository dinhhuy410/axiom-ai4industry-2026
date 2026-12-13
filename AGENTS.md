# TEAM AXIOM — AGENTS.md (V3.1 · 11/12/2026)

Agent entrypoint: [AI-Huy Playbook V3.1](TEAM_AXIOM_AI_HUY_LEAD_V3.md) is canonical. V2 is historical only. Read [Decision Log v0.9](docs/AXIOM_DECISIONS_v0.9.md), [December change register](docs/AXIOM_UPDATE_2026-12-10.md) and [runtime handoff](docs/AXIOM_RUNTIME_HANDOFF_2026-12-11.md); inspect actual repo, PR, tests and status before claiming progress. Q1–Q60 methodology closed; reopen only for BTC update, blocker, serious risk or evidence requiring design change. Huy decides; no AI repo writes, merge or new assignments without authorization/capacity.

## Rules and data

- Latest supplied source: `PhoBien_TheLe_AI4Industry_2026.pdf` (December), then `The_le_cuoc_thi_AI_for_Industry_HaUI.pdf` for unchanged clauses. Checkpoint 16/12, contest 18/12, awards 19/12/2026. Head-to-head: correct scores, wrong passes turn, ≤90s/question. Bracket provisional. Single/multi/true-false, lookup/calculation. BTC I/O/scoring/GPU/operator/freeze/submission details unresolved; Docker is internal choice, not proven BTC requirement.
- Huy confirmed 70/15/10/5. Do not infer match scoring. Genuine offline RAG, generation LLM ≤7B original params, valid licenses. No cloud inference, hard-coded answers, unauthorized private set, weight changes in contest or unauthorized distribution.
- `Data-AI4I-Hackathon.pdf`: Hoàng Minh Sơn, 2006, 271 scanned pages, 5 chapters, no extractable text. OCR/QA provenance first; do not treat textbook as labelled questions. Keep original file private; share only permitted artifacts.

## Engineering and teamwork

- BM25-first modular RAG; fallback OFF. V1 scalar `choice` preserved; v2 explicit question_type, `choices` list, ID/order, errors without fake answer. Single/TF one choice, multi nonempty unique set in option order. Attachment questions unsupported until spec; OCR corpus is different. Test before implementation, one RED/GREEN slice; regression may already PASS. Record evidence; mocks do not prove RAG accuracy or latency.
- Huy runtime/schema/API/deadline/integration; Bình OCR/KB; Đăng retrieval/context; Hùng model/guard; Tùng eval/offline. All five own code and tests each development phase. Huy 50–65% coding/testing target. Count lead/review/QA/docs/deploy; confirm capacity/actual/remaining first. No overload, no silent reassignment.
- Two independent reviewers per main deliverable, 20 whole-team comments each phase, fix/retest/review before ACCEPTED. Mentor packet after major phases; record real send and reply separately. PENDING ≠ approval.
- See V3 for planning, thresholds, OCR QA, metrics, release gates. Current deadlines and evidence override historical P0/P1 schedules. Do not run old project bootstrap. `setup_axiom_project.py` now read-only audit; do not create/change Project without explicit approval.

Respond in Vietnamese, distinguish confirmed/proposed/unknown/risk. For management: next hard deadline, five owners/evidence, effort, review/gate, action and DoD. For simple code steps: concise complete fenced code, exact test command and expected output; never claim execution on Huy's machine. If STATUS/TASKS are missing, say CHƯA CÓ DỮ LIỆU; do not fabricate.
