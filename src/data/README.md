# Data & Knowledge Base — Bình

Corpus và BM25 Index đã dựng sẵn cho nhóm; không cần chạy lại OCR, Extraction,
Cleaning, Chunking hoặc Indexing để sử dụng.

## Cấu trúc và công nghệ

- kb.py: CLI load/search/validate/verify-data/resolve-source/rebuild.
- kb_candidate/: Candidate API, Unicode tokenizer, BM25, atomic packing và validation.
- kb_handoff.py: source resolver, corpus và delivery integrity.
- ocr_pipeline/, production.py, cleaning.py, recovery_*.py: pipeline tái tạo.
- config/, manifests/, resources/: cấu hình và model/license identities.
- tests/data/: giữ đủ 325 assertions; research runners đã archive cá nhân.
- handoff_transfer.py và handoff_smoke.py: phân phối và portable/offline checks.

Runtime dùng Python ≥3.12 standard library. OCR rebuild mới cần PyMuPDF,
Tesseract vie/eng, PaddleOCR/PaddlePaddle, OpenCV và requirements đã pin.

## Giải nén dữ liệu

Nhận code từ GitHub và data/data_kb_handoff.zip. ZIP chỉ chứa data/, không chứa
bản sao code/tests. Giải nén vào root mới, kiểm checksum trước khi copy data/
vào repository; không ghi đè dữ liệu khác chưa đối chiếu:

    python -B src/data/handoff_transfer.py unpack --package data/data_kb_handoff.zip --output received_data
    if ($LASTEXITCODE -ne 0) { throw 'Unpack/checksum failed' }

KB: data/knowledge_base_candidates/selected_candidate/; index: index/inverted.json.
Corpus: data/structured_corpus/corpus_source_refined/. Provenance: data/provenance/.
Resources, delivery manifest, quality và license evidence nằm trong data/handoff/.

## Load/search và public interface

Tại repository root, Python 3.12/3.13:

    python -m venv --without-pip .venv-kb
    if ($LASTEXITCODE -ne 0) { throw 'Runtime environment failed' }
    $kbPython = Join-Path (Get-Location) '.venv-kb/Scripts/python.exe'
    foreach ($kbCommand in @('verify-data','status','validate')) {
        & $kbPython -B src/data/kb.py $kbCommand
        if ($LASTEXITCODE -ne 0) { throw "Data/KB failed: $kbCommand" }
    }
    & $kbPython -B src/data/kb.py search --query 'Điều kiện truyền thông RS-485' --top-k 3

Nếu venv hợp lệ đã có, dùng lại interpreter. Không cần pip install hoặc OCR env vars.

    import sys
    sys.path.insert(0, 'src/data')
    from kb_candidate.package import Candidate
    kb = Candidate('data/knowledge_base_candidates/selected_candidate')
    evidence = kb.search('Điều kiện truyền thông RS-485', k=3)

Đăng có thể dùng adapter này để tích hợp Retrieval; chưa có bằng chứng đã tích hợp.
Evidence giữ canonical text, chunk/unit IDs, score, exact spans và source references.

## Provenance, tests và rebuild

validate kiểm corpus/snapshots/ownership/maps; verify-data chỉ kiểm dữ liệu, tránh
phụ thuộc LF/CRLF của Git source. Source pixels/PDF/model binaries không nằm trong
ZIP. resolve-source cần resource ID và authorized source root; thiếu ảnh không
ngăn load/search nhưng không được coi pixel resolution đã hoạt động độc lập.

Full regression cần Python baseline/specialist đã pin, AXIOM_RESOURCE_ROOT và
AXIOM_OCR_PYTHON; không cần chúng cho runtime:

    & $ocrPython -B src/data/recovery_regression.py --product data/validation_replay
    if ($LASTEXITCODE -ne 0) { throw '301-test regression failed' }
    & $ocrPython -B -m unittest discover -s tests/data -p test_kb_handoff.py
    if ($LASTEXITCODE -ne 0) { throw '24-test handoff regression failed' }

kb.py rebuild --output <new_directory> tái tạo một selected candidate; validate
--deep mới dựng index để parity. Load thường không dựng lại index. OCR/cleaning/
review dùng entry points trong data/handoff/REBUILD.md khi thực sự cần, giữ nguyên
resource hashes, RAM guard và source binding; không áp dụng review cũ vào snapshot mới.

## Chất lượng và giới hạn

271 trang; accepted native coverage 95,04% (95.776/100.770), 4.994 withheld.
1.573 chunks, 4.812 eligible units giữ đủ; không thêm unresolved vào index.
Fixed-size 128, Unicode, overlap 0; BM25 k1=1,5, b=0,75.
Internal final Budget Complete Evidence Recall 93,18%, baseline 88,64%; không phải
MCQ/semantic accuracy. MRR không tốt hơn baseline; nhãn assistant/corpus-grounded,
alternative evidence chưa đầy đủ và còn residual OCR errors.

VALIDATED_CANDIDATE; PROVISIONAL; Quality PARTIAL; knowledge_base_authorized=false.
Quyền chia sẻ vào repository nhóm đã được user xác nhận; không suy ra quyền phân
phối không giới hạn hoặc official release approval. Giữ evidence để review.
