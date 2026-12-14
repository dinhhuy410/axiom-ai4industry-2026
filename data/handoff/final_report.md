# Báo cáo final testing, cleanup và bàn giao Data/KB

Thông tin tinh gọn mới nhất: đã archive 18 module nghiên cứu/one-off, bảo toàn
325 tests và 53-query parity. ZIP hiện là data-only, code/tests dùng từ repository.
SHA-256 mới: efb546515437f1b6509a1d072493cd3b2f04513d9560e04d12c5d74b0b34f5e0.
Candidate manifest, canonical corpus/index/maps/provenance và các trạng thái chất
lượng không đổi. Chưa commit/push bản tinh gọn. Nội dung lịch sử phía dưới được
giữ nguyên; phương thức và checksum ZIP cũ được thay bởi thông tin trên.

## A. Tổng quan

**PASS kỹ thuật**; phát triển cá nhân hoàn thành. Quality PARTIAL, selection PROVISIONAL; VALIDATED_CANDIDATE, authorization false, không RELEASED. Không phụ thuộc tiến độ các module khác.

## B. Final testing trước cleanup

301/301 PASS bằng runner cũ với đúng hai interpreter. Candidate thực tế và trusted loader khớp 4.812 units; 1.573 chunks. Đã khóa baseline hashes và ranking/evidence của 53 truy vấn, gồm các câu final/failure đã biết; chỉ so sánh bảo toàn, không tuning.

## C. Lỗi kỹ thuật và sửa đổi

Loader cũ dựng BM25 lại mỗi lần load. Đã chuyển thành verify_index=True tùy chọn; mặc định đọc index có sẵn. Bổ sung kiểm tra inventory bắt buộc, policy authorization, query/top-k, portable source resolver, delivery verification và an toàn ZIP. Không đổi thuật toán/tokenizer/config. Preparation recipe ban đầu cho phép root ngoài boundary runner; đã sửa và có regression test. Preflight OCR hiện bị guard chặn vì RAM, không hạ guard.

## D. Audit workspace

90,033 files, 4,873.18 MiB; có inventory per-file, import graph, dynamic/process calls, external references, Git và checksum duplicate detection cho file ≥1 MiB. Không suy ra dead code chỉ từ static import. Shared modules, Git metadata và file ownership khác giữ nguyên.

## E. Cleanup statistics

| Phân loại | Files | Dung lượng ban đầu |
| --- | ---: | ---: |
| KEEP | 27,514 | 1,500.74 MiB |
| MIGRATE | 273 | 200.41 MiB |
| ARCHIVE | 39,313 | 2,137.87 MiB |
| DELETE | 22,933 | 1,034.16 MiB |

ARCHIVE gồm lịch sử giữ nguyên vị trí ngoài product và file thực sự di chuyển. Đã di chuyển archive 27,442 files (997.92 MiB), migrate 273 files, xóa 22,933 cache files (1,034.16 MiB). Xóa 12,608 thư mục đã rỗng. Không recursive deletion. Snapshot migration không giữ bản archive trùng byte.

Logical workspace trước 4,873.18 MiB; sau, không gồm archive ngoài product/audit đang lưu chuyển, 2,879.78 MiB. Net disk-free tăng quan sát 156.43 MiB; khác logical deletion vì hardlinks, output mới và hoạt động hệ thống. Source backup 0.08 MiB. Archive di chuyển cùng volume, không tạo bản copy lớn.

## F. Thành phần xóa/di chuyển

Xóa đúng package cache của baseline uv và Paddle setup; không xóa hai venv hoặc managed Python. Archive các corpus trung gian, extraction/checkpoints, source recovery evidence, 31-config experiment và tài liệu kỹ thuật đã hợp nhất. Giữ đủ code/algorithms/tests cho reproducibility. Giữ nguyên các personal resources/research còn dependency hoặc giá trị chứng cứ, có checksum manifest riêng ngoài product.

## G. Công nghệ và dependencies

Runtime Python standard library, JSON/JSONL, SHA-256, Unicode BM25. Rebuild giữ pin Python 3.12.13, baseline/specialist requirements, Tesseract vie/eng, Latin OCR, PP-DocLayout-S, SLANet_plus, PP-FormulaNet-S và OpenCV. Licenses/model cards và resource hashes khai báo trong rebuild_resources/models manifest; không ship models/binaries/venvs, không tự duyệt redistribution.

## H. Cấu trúc Axiom

Code/tests Data/KB trong src/data và tests/data. data giữ corpus_source_refined, selected_candidate, provenance, handoff và một ZIP bàn giao. Chỉ một candidate hoạt động; research/fixture/audit đầy đủ nằm ngoài product trong archive. Root README/shared configs/.gitignore và module đồng đội không sửa.

## I. Môi trường cá nhân

Hai môi trường baseline/specialist và managed Python còn nguyên absolute bindings để giữ regression/rebuild. Tên môi trường lịch sử không đổi vì đổi trực tiếp có thể làm hỏng interpreter. Hai download caches đã dọn. Research/benchmarks/source evidence còn giá trị được archive tại chỗ có manifest; không phải dependency của load/search. Không đóng gói môi trường cá nhân.

## J. Đường dẫn bàn giao

- Corpus: data/structured_corpus/corpus_source_refined/
- KB/chunks/source/context: data/knowledge_base_candidates/selected_candidate/
- Index: selected_candidate/index/inverted.json
- Provenance: data/provenance/ và data/handoff/resource_manifest.json
- README: src/data/README.md
- Gói duy nhất: data/data_kb_handoff.zip
- File list/checksums: data/handoff/delivery_manifest.json

## K. Regression trước/sau

Trước 301 PASS; sau 301 regression cũ + 24 handoff tests = **325/325 PASS**. Không xóa test chính thức. Có tests cho no-reindex load, invalid/missing/corrupt data, authorization, resolver/traversal, recipe scope và ZIP.

## L. Clean-environment smoke

Đã giải nén gói vào root độc lập; tạo venv bằng Python system ngoài môi trường cá nhân. Interpreter `D:\AI4Industry\handoff_smoke\product\.venv-kb\Scripts\python.exe`; base `C:\Program Files\Python313`. Xóa environment variables/search paths cũ, chặn old workspace bằng audit hook, chặn socket/DNS. Guard đã được thử bằng truy cập bị từ chối thực tế. Unexpected accesses 0, external third-party imports 0. Load/search không dựng index/pack chunks. 53 truy vấn có evidence/ranking/score hashes bằng baseline.

## M. Offline, portable và deterministic

Offline/portable load/search PASS. Rebuild đúng một selected config ở root mới cho tất cả canonical artifact hashes bằng nhau; không rerun 31 cấu hình. README quick-start verify-data/status/validate/search và venv creation đã chạy thật trên root độc lập.

## N. Nội dung và checksum

24,075 historical protected inputs được bảo toàn tại vị trí gốc, migration/archive hoặc source backup hợp lệ. Baseline không thất lạc file. Candidate manifest SHA-256 `65bc0d74d488fe4f28f3004007c4f14a3505eb6434538ba9c54b97e7983eb583` giữ nguyên; 100% units/spans, unresolved leakage/atomic/dependency/provenance/content modification violations 0 theo validators. Các source changes có backup/lineage; không thay code OCR/Quality Gate hoặc verification status.

## O. Cách bàn giao thực tế

Chuyển code + ZIP (37.94 MiB), SHA-256 `bc58ed4f9f6ae43e259f005d684c37c8ea998eb26482ef8379b8229ea258a26e` và báo cáo này. Người nhận giải nén theo TRANSFER.md, tạo Python runtime và load/search ngay; không cần OCR/cleaning/chunking/indexing, models hoặc research archive. PDF/images không nằm trong payload; resource mapping/hash và hướng dẫn cung cấp nguồn được cấp quyền có sẵn. Source image resolution chỉ PASS khi supply archive resource root, không tuyên bố ảnh được cung cấp độc lập.

## P. Git và file thay đổi

Branch `feat/data-pipeline-migration`, HEAD `68947b85128aa1c1ee4e0ae377c822e1bfb3344f` không đổi. Không Git write operations. Hai README có trạng thái modified từ trước; chỉ src/data/README.md được cập nhật trong nhiệm vụ này. data/README.md giữ nguyên. Scope code chỉ src/data, tests/data; data phần lớn ignored. Danh sách source changes/new files trong final_summary.json và archive inventory.

## Q. Giới hạn và review

Coverage native 95,04% không phải semantic accuracy; 4.994 withheld native words, 810 unresolved review alerts/208 bundles còn giữ. Internal final 93,18% so với 88,64% không phải MCQ accuracy; nhãn assistant/corpus-grounded, alternatives chưa đầy đủ, MRR selected thấp hơn baseline, chưa abstention. Quality PARTIAL; peer/mentor/official release PENDING. Tiến độ/code/tests riêng của Huy, Đăng, Hùng, Tùng ngoài scope: CHƯA CÓ DỮ LIỆU trong nhiệm vụ này. Không liên hệ hoặc giả lập reviewer; Bình bàn giao phần cá nhân để họ review.

## R. Thời gian và tài nguyên

56.40 phút từ audit baseline capture; disk free cuối 14.68 GiB. Rebuild OCR resource integrity PASS nhưng model-start guard chặn ở 1.420 MiB RAM khả dụng; runtime KB clean smoke PASS. Không fresh OCR, tải model, external API hoặc thay Python toàn cục. RSS/performance của experiment cũ không được coi là peak toàn phiên cleanup.

## S. Kết luận

Phát triển cá nhân hoàn thành; technical handoff PASS, quality PARTIAL, VALIDATED_CANDIDATE và knowledge_base_authorized=false. Dừng tại bàn giao cục bộ, chưa phát hành chính thức.


## Bổ sung bàn giao GitHub

Chủ dữ liệu xác nhận quyền chia sẻ processed corpus/KB lên repository nhóm. Bàn giao duy nhất qua GitHub, nhánh `feat/data-pipeline-migration`; ZIP tại `data/data_kb_handoff.zip`. Giải nén vào root mới và chỉ copy data để tránh ghi đè code. Không cần chạy lại pipeline hoặc nhận môi trường cá nhân.

SHA-256 ZIP mới: `bc0ca51503548a9b55b515f70b2fc004f2b9facc55a08193d0e7e0bf1d10bfd8`. CRC và toàn bộ delivery checksums PASS; candidate manifest, canonical content, IDs và index không đổi. Nội dung báo cáo kỹ thuật lịch sử ở trên được giữ nguyên; checksum/phương thức cũ được thay thế bởi phần bổ sung này. Không cấp official release authorization.
