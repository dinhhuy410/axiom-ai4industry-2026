# Data & Knowledge Base — Bình

## Overview

Data/KB cung cấp corpus đã xử lý, canonical evidence và **BM25 Index dựng sẵn** cho Retrieval. Mặc định chỉ load/search; không chạy lại OCR, Extraction, Cleaning, Chunking hoặc Indexing.

Trạng thái **VALIDATED_CANDIDATE**, lựa chọn **PROVISIONAL**, `knowledge_base_authorized=false`. Hoàn thiện cá nhân về kỹ thuật không thay thế peer review, mentor gate hoặc quyền phát hành chính thức.

## Technologies

| Thành phần | Vai trò |
| --- | --- |
| Python ≥3.12, standard library | Load/search/validate, không cần third-party packages |
| JSON/JSONL, SHA-256 | Canonical data, portable inverted index, checksum/provenance |
| Unicode tokenizer, BM25 | Fixed-size 128, overlap 0; k1=1,5; b=0,75 |
| PyMuPDF, Tesseract vie+eng | Render và text OCR khi cần rebuild |
| PaddleOCR/PaddlePaddle, OpenCV | Specialist đã freeze cho layout/bảng/công thức và geometry |

OCR dependencies chỉ cần cho rebuild/regression đầy đủ, không cần để sử dụng Knowledge Base có sẵn.

## Project Structure

```text
src/data/
  kb.py                          # CLI sử dụng mặc định
  kb_handoff.py                  # Portable resources, corpus/delivery validation
  kb_candidate/                  # Canonical packing, BM25, candidate build/load
  config/, manifests/, resources/ # OCR config và resource identities
  requirements-runtime.txt       # Không có third-party runtime dependencies
  requirements-baseline.txt      # Dependencies OCR baseline đã pin
  requirements-specialist.txt    # Dependencies specialist đã pin
  cli.py, production.py          # Extraction, checkpoint/resume, integrity/statistics
  cleaning.py, corpus_cleaning.py # Cleaning và structured corpus
  recovery_*.py, review_*.py      # Source-bound review/recovery và validation
  kb_candidate_cli.py            # Research/replay runner, không dùng cho quick start
  handoff_*.py                   # Audit, cleanup có manifest, kiểm chứng bàn giao
tests/data/                      # Unit/regression/integration tests chính thức
data/
  structured_corpus/corpus_source_refined/
  knowledge_base_candidates/selected_candidate/
  provenance/                    # Snapshots/review records không đổi byte
  handoff/                       # Delivery/resources, quality, rebuild metadata
  handoff/testing_summary.json   # Regression và invariant checks
```

Runtime đọc postings có sẵn. Chỉ `validate --deep` dựng index tạm để kiểm tra parity. Không đổi canonical content, chunk IDs, index hoặc ranking.

## Processed Data

| Dữ liệu | Đường dẫn từ repository root |
| --- | --- |
| Refined Structured Corpus | `data/structured_corpus/corpus_source_refined/` |
| Knowledge Base | `data/knowledge_base_candidates/selected_candidate/` |
| Canonical chunks | `.../selected_candidate/chunks.jsonl` |
| BM25 Index | `.../selected_candidate/index/inverted.json` |
| Source/context mapping | `source_map.jsonl`, `context_map.jsonl` trong candidate |
| Unit collection, metadata, config | `canonical_collection.jsonl`, `documents.json`, `configuration.json` trong candidate |
| Checksums bàn giao | `data/handoff/delivery_manifest.json` |
| Source resources | `data/handoff/resource_manifest.json` |
| Quality evidence | `data/handoff/quality/` |

Retrieval sử dụng `Candidate(path).search(query, k)` để nhận canonical text, chunk/unit IDs, scores, page/bbox và source references. Adapter thuộc Data/KB; chưa tích hợp chính thức với module của Đăng.

**Toàn bộ sản phẩm được bàn giao trên GitHub**, nhánh `feat/data-pipeline-migration`.
Sau khi nhận đúng nhánh/commit, ZIP có sẵn tại `data/data_kb_handoff.zip` và báo cáo
tại `data/handoff/final_report.md`. Giải nén ZIP vào thư mục mới, rồi chỉ copy phần
`data/` cần thiết vào checkout; không ghi đè code đồng đội. Xem TRANSFER.md bên
trong ZIP. Không cần nhận môi trường nghiên cứu cá nhân hoặc chạy lại pipeline.

## Quick Start

PowerShell tại repository root, Python 3.12/3.13 đã cài:

```powershell
python -m venv --without-pip .venv-kb
if ($LASTEXITCODE -ne 0) { throw 'Không tạo được runtime environment' }
$kbPython = Join-Path (Get-Location) '.venv-kb/Scripts/python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
foreach ($kbCommand in @('verify-data', 'status', 'validate')) {
    & $kbPython -B src/data/kb.py $kbCommand
    if ($LASTEXITCODE -ne 0) { throw "Data/KB command failed: $kbCommand" }
}
& $kbPython -B src/data/kb.py search --query 'Điều kiện truyền thông RS-485' --top-k 3
if ($LASTEXITCODE -ne 0) { throw 'Search failed' }
```

Không cần activate, pip install hoặc OCR environment variables. Nếu `.venv-kb` đã hợp lệ, dùng interpreter đó thay vì tạo lại.

```python
import sys
sys.path.insert(0, 'src/data')
from kb_candidate.package import Candidate
kb = Candidate('data/knowledge_base_candidates/selected_candidate')
evidence = kb.search('Điều kiện truyền thông RS-485', k=3)
print(evidence[0]['text'], evidence[0]['source_references'])
```

Source spans và snapshot hashes được đóng gói. **Ảnh nguồn không nằm trong gói processed data**; PDF cục bộ cũng không thuộc manifest chuyển giao mặc định. Muốn xem ảnh phải có bộ nguồn được cấp quyền. Dùng `resolve-source --resource-id source_image:<sha256> --source-root <source_root>` theo resource manifest. Chưa cung cấp ảnh thì không tuyên bố pixel resolution hoạt động độc lập; thiếu ảnh không ngăn load/search.

## Rebuild

Thông thường không cần rebuild. Để kiểm chứng đúng một cấu hình đã chọn:

```powershell
& $kbPython -B src/data/kb.py validate --deep
if ($LASTEXITCODE -ne 0) { throw 'Deep validation failed' }
& $kbPython -B src/data/kb.py rebuild --output data/rebuild_check/candidate
if ($LASTEXITCODE -ne 0) { throw 'Rebuild failed' }
```

Output phải mới. Chỉ dựng lại từ eligible collection đã đóng gói, không chạy lại 31 cấu hình hoặc tuning final test.

Để tái tạo từ PDF, dùng Python baseline/specialist riêng theo requirements đã pin và `data/handoff/rebuild_resources.json`. Đặt `AXIOM_RESOURCE_ROOT`, `AXIOM_OCR_PYTHON`; dùng `production.py` cho extraction, `cleaning.py` và `recovery_corpus.py` cho corpus. Chi tiết lệnh, resource layout, full regression và lịch sử trong `data/handoff/REBUILD.md`. Không sao chép hoặc đổi tên virtual environment/managed Python. Không bỏ guard hoặc thay checksum khi thiếu tài nguyên.

## Quality and Limitations

- 271 trang; accepted native-word coverage **95,04%** (95.776/100.770), không phải semantic accuracy. 4.994 native words withheld; 810 queue items/208 bundles.
- **1.573 chunks**, **4.812 eligible units**, preservation **100%**; 95.817 source words gồm 41 image-derived graph words, khác mẫu số native OCR.
- Internal final Budget Complete Evidence Recall **93,18%** (41/44), baseline **88,64%** (39/44). Không phải MCQ accuracy; MRR không tốt hơn baseline.
- Unresolved không tự chuyển sang trusted data. Còn residual OCR errors, thiếu context và alternative evidence chưa đầy đủ.
- Dataset do assistant tạo từ corpus, chưa human-verified; chưa có abstention policy. Inferred headings/labels độc lập không thành verified graph relations.
- Chỉ bàn giao cục bộ cho review. Independent review, mentor approval và quyền phân phối tài liệu/model chưa được tự cấp; không RELEASED.
