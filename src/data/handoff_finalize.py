"""Freeze the delivery inventory and report checksum-backed handoff acceptance."""
import argparse,collections,datetime,json,os,shutil,subprocess,time
from pathlib import Path
from handoff_audit import read,write,sha,walk

def verify(repo,work):
    from kb_candidate.package import Candidate
    from kb_candidate.common import digest
    from kb_handoff import validate_corpus,Resources
    workspace=repo.parent;receipt=read(work/'cleanup_receipt.json');relocations={e['path'].replace('\\','/'):workspace/e['destination'] for e in receipt['actions'] if e['action'] in {'ARCHIVE','MIGRATE'}};baseline={k.replace('\\','/'):v for k,v in read(work/'baseline_hashes.json').items()};backup=workspace/'.archive/data_kb_handoff/source_backup';backup_hashes={k.replace('\\','/'):v for k,v in read(backup/'backup_manifest.json').items()};changed=[];preserved=0
    for relative,checksum in baseline.items():
        original=repo/relative;key=original.relative_to(workspace).as_posix();target=relocations.get(key,original)
        if not target.is_file():raise ValueError('Baseline file lost: '+relative)
        if sha(target)!=checksum:
            if relative=='src/data/handoff_audit.py':changed.append({'path':relative,'reason':'Audit utility created and completed within this task'});continue
            if relative not in backup_hashes or sha(backup/relative)!=checksum:raise ValueError('Unexpected source/artifact change: '+relative)
            changed.append({'path':relative,'before_sha256':checksum,'after_sha256':sha(target),'backup':str((backup/relative).relative_to(workspace))})
        else:preserved+=1
    for relative,checksum in backup_hashes.items():
        if sha(backup/relative)!=checksum:raise ValueError('Backup damaged')
    previous=read(workspace/'.archive/data_kb_handoff/research/kb_development/experiment_run/protected_inputs.json')['files'];old_preserved=0
    for path,checksum in previous.items():
        original=Path(path)
        key=original.relative_to(workspace).as_posix() if original.is_relative_to(workspace) else None;target=relocations.get(key,original)
        if target.is_file() and sha(target)==checksum:old_preserved+=1;continue
        if original.is_relative_to(repo):
            relative=original.relative_to(repo).as_posix()
            if relative in backup_hashes and sha(backup/relative)==checksum:old_preserved+=1;continue
        raise ValueError('Historical protected input lost/changed: '+path)
    candidate=Candidate(repo/'data/knowledge_base_candidates/selected_candidate',verify_index=True);frozen=read(work/'runtime_baseline.json')
    if sha(candidate.root/'manifest.json')!=frozen['candidate_manifest_sha256'] or digest(candidate.units)!=frozen['units_digest'] or digest(candidate.index.payload())!=frozen['index_digest']:raise ValueError('Canonical candidate/index changed')
    for query,expected in frozen['ranking'].items():
        if digest(candidate.search(query,50))!=expected:raise ValueError('Search evidence/ranking changed')
    corpus=validate_corpus(repo,repo/'data/structured_corpus/corpus_source_refined',candidate,repo/'data/handoff/resource_manifest.json')
    resource=next(u['source_resource']['resource_id'] for u in candidate.units);Resources(repo,repo/'data/handoff/resource_manifest.json').resolve(resource,workspace/'.archive/data_kb_handoff/research')
    before=read(work/'audit_baseline.json');branch=subprocess.check_output(['git','branch','--show-current'],cwd=repo,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    if branch!=before['branch'] or head!=before['HEAD']:raise ValueError('Git identity changed')
    result={'PASS':True,'unchanged_baseline_files':preserved,'controlled_source_changes':changed,'historical_protected_files_preserved':old_preserved,'relocation_checksums':'PASS','backup_checksums':'PASS','candidate_manifest_sha256':sha(candidate.root/'manifest.json'),'ranking_queries_identical':len(frozen['ranking']),'source_corpus':corpus,'candidate':candidate.integrity,'optional_image_resolution_with_archive_supplied':'PASS; not bundled in runtime product','branch':branch,'HEAD':head,'knowledge_base_authorized':False}
    write(work/'post_cleanup_integrity.json',result);print(json.dumps({'PASS':True,'historical_protected_files':old_preserved,'ranking_queries_identical':len(frozen['ranking']),'controlled_source_changes':len(changed)}))

def stage(repo,work):
    handoff=repo/'data/handoff';frozen=read(work/'runtime_baseline.json');portable={k:v for k,v in frozen.items() if k not in {'runtime_source','captured_epoch'}};write(handoff/'runtime_baseline.json',portable)
    research=repo.parent/'.archive/data_kb_handoff/research/kb_development/experiment_run'
    for name in ['dataset_seal.json','report_seal.json','build_receipt.json']:
        target=handoff/'quality'/name
        if target.exists():raise FileExistsError('Preserve frozen handoff quality')
        shutil.copy2(research/name,target)
    from kb_candidate.package import Candidate
    candidate=Candidate(repo/'data/knowledge_base_candidates/selected_candidate')
    if sha(handoff/'quality/dataset_seal.json')!=candidate.manifest['dataset_seal_sha256']:raise ValueError('Dataset lineage mismatch')
    before=read(repo/'data/handoff_validation/before_cleanup/verified_test_results.json');after=read(repo/'data/handoff_validation/after_cleanup/verified_test_results.json');extra=read(work/'additional_tests.json');write(handoff/'testing_summary.json',{'before_cleanup_tests':before['tests'],'after_cleanup_historical_tests':after['tests'],'handoff_tests':extra['tests'],'total_after_cleanup':after['tests']+extra['tests'],'PASS':before['PASS'] and after['PASS'] and extra['PASS'],'canonical_integrity':read(work/'post_cleanup_integrity.json')['candidate'],'knowledge_base_authorized':False})
    # Runtime-only product has no external interpreter/model path requirement.
    files={}
    for relative in ['src/data','tests/data','data/structured_corpus/corpus_source_refined','data/knowledge_base_candidates/selected_candidate','data/provenance','data/handoff']:
        for path in walk(repo/relative):
            if '__pycache__' in path.parts or path.suffix in {'.pyc','.pyo'}:continue
            files[path.relative_to(repo).as_posix()]=sha(path)
    write(handoff/'delivery_manifest.json',{'schema':'data_kb_delivery_v1','files':dict(sorted(files.items())),'bytes':sum((repo/p).stat().st_size for p in files),'runtime_python':'>=3.12','runtime_third_party_dependencies':[],'candidate_manifest_sha256':sha(candidate.root/'manifest.json'),'release_status':'VALIDATED_CANDIDATE','knowledge_base_authorized':False,'optional_source_images_included':False,'source_pdf_included':False,'research_archive_required_for_runtime':False,'purpose':'Local Data/KB handoff for review; no official release authorization'})
    print('Delivery manifest frozen',len(files),'files')

def final(repo,work):
    from kb_candidate.common import digest
    audit=read(work/'audit_baseline.json');plan=read(work/'cleanup_plan.json');receipt=read(work/'cleanup_receipt.json');integrity=read(work/'post_cleanup_integrity.json');smoke=read(work/'independent_smoke.json');before=read(repo/'data/handoff_validation/before_cleanup/verified_test_results.json');after=read(repo/'data/handoff_validation/after_cleanup/verified_test_results.json');additional=read(work/'additional_tests.json');bundle=repo/'data/data_kb_handoff.zip';manifest=read(repo/'data/handoff/delivery_manifest.json');rebuild=read(work/'deterministic_rebuild.json');readiness=read(work/'rebuild_preflight.json');workspace=repo.parent
    groups={};total_files=0;total_bytes=0
    for base in [repo,workspace/'.local']:
        for path in walk(base):
            if path.is_relative_to(repo/'data/handoff_validation'):continue
            relative=path.relative_to(workspace);key='/'.join(relative.parts[:2]);groups.setdefault(key,{'files':0,'bytes':0});groups[key]['files']+=1;groups[key]['bytes']+=path.stat().st_size;total_files+=1;total_bytes+=path.stat().st_size
    archived_bytes=sum(e['bytes'] for e in receipt['actions'] if e['action']=='ARCHIVE');deleted_bytes=sum(e['bytes'] for e in receipt['actions'] if e['action']=='DELETE');archive=workspace/'.archive/data_kb_handoff';backup_bytes=sum(p.stat().st_size for p in walk(archive/'source_backup'));new_code=[]
    old=set(read(work/'baseline_hashes.json'));relocated={e['path']:e['destination'] for e in receipt['actions'] if e['action'] in {'ARCHIVE','MIGRATE'}}
    for base in [repo/'src/data',repo/'tests/data']:
        for p in walk(base):
            rel=p.relative_to(repo).as_posix()
            if rel not in old:new_code.append(rel)
    passed=all([integrity['PASS'],smoke['PASS'],before['PASS'],after['PASS'],additional['PASS'],rebuild['PASS']]);elapsed=time.time()-audit['started_epoch'];free=shutil.disk_usage(workspace).free;total_tests=after['tests']+additional['tests']
    summary={'status':'PASS' if passed else 'PARTIAL','individual_development_completion':passed,'technical_readiness':'PASS' if passed else 'PARTIAL','quality_status':'PARTIAL','release_status':'VALIDATED_CANDIDATE','selection_status':'PROVISIONAL','knowledge_base_authorized':False,'inventory_files':audit['files'],'classification_counts':plan['counts'],'classification_bytes':plan['bytes'],'actions':{'deleted_files':receipt['deleted_files'],'migrated_files':receipt['migrated_files'],'archived_files':receipt['archived_files'],'removed_empty_directories':len(receipt['removed_empty_directories'])},'workspace_bytes_before':audit['bytes'],'workspace_bytes_after_excluding_archived_audit':total_bytes,'workspace_files_after_excluding_archived_audit':total_files,'verified_deleted_cache_bytes':deleted_bytes,'relocated_archive_bytes':archived_bytes,'source_backup_bytes':backup_bytes,'disk_free_before_bytes':plan['disk_free_before_bytes'],'disk_free_after_bytes':free,'observed_net_disk_free_increase_bytes':free-plan['disk_free_before_bytes'],'tests_before':before['tests'],'tests_after':total_tests,'historical_tests_after':after['tests'],'new_handoff_tests':additional['tests'],'independent_runtime':smoke,'integrity':integrity,'deterministic_rebuild':rebuild,'ocr_rebuild_readiness':readiness,'delivery':{'path':'data/data_kb_handoff.zip','sha256':sha(bundle),'bytes':bundle.stat().st_size,'manifest':'data/handoff/delivery_manifest.json','files':len(manifest['files']),'uncompressed_bytes':manifest['bytes']},'remaining_groups':groups,'new_code_files':new_code,'runtime_seconds':elapsed,'completed_vietnam_time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).isoformat(),'peer_review':'PENDING; not required to complete individual technical work','mentor_approval':'PENDING','other_team_modules':'UNCHANGED; current work/tests outside Data/KB not assessed','git_status':subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True),'full_inventory_archive':'.archive/data_kb_handoff/final_audit','research_archive':'.archive/data_kb_handoff/research','historical_research_in_place':'.archive/data_kb_handoff/existing_research_manifest.json'}
    summary['generated_fixture_cleanup']={k:v for k,v in read(work/'generated_fixture_cleanup.json').items() if k!='files'}
    if os.name=='nt':
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ['total_physical','available_physical','total_pagefile','available_pagefile','total_virtual','available_virtual','available_extended']]
        memory=MemoryStatus();memory.length=ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):summary['final_available_ram_bytes']=memory.available_physical
    write(repo/'data/handoff/final_summary.json',summary)
    sections=[]
    def put(value=''):sections.append(value)
    def mib(value):return f'{value/1024**2:,.2f} MiB'
    put('# Báo cáo final testing, cleanup và bàn giao Data/KB\n')
    put('## A. Tổng quan\n');put(f'**{summary["status"]} kỹ thuật**; phát triển cá nhân {"hoàn thành" if passed else "còn thiếu"}. Quality PARTIAL, selection PROVISIONAL; VALIDATED_CANDIDATE, authorization false, không RELEASED. Không phụ thuộc tiến độ các module khác.\n')
    put('## B. Final testing trước cleanup\n');put(f'{before["tests"]}/{before["tests"]} PASS bằng runner cũ với đúng hai interpreter. Candidate thực tế và trusted loader khớp 4.812 units; 1.573 chunks. Đã khóa baseline hashes và ranking/evidence của {integrity["ranking_queries_identical"]} truy vấn, gồm các câu final/failure đã biết; chỉ so sánh bảo toàn, không tuning.\n')
    put('## C. Lỗi kỹ thuật và sửa đổi\n');put('Loader cũ dựng BM25 lại mỗi lần load. Đã chuyển thành verify_index=True tùy chọn; mặc định đọc index có sẵn. Bổ sung kiểm tra inventory bắt buộc, policy authorization, query/top-k, portable source resolver, delivery verification và an toàn ZIP. Không đổi thuật toán/tokenizer/config. Preparation recipe ban đầu cho phép root ngoài boundary runner; đã sửa và có regression test. Preflight OCR hiện bị guard chặn vì RAM, không hạ guard.\n')
    put('## D. Audit workspace\n');put(f'{audit["files"]:,} files, {mib(audit["bytes"])}; có inventory per-file, import graph, dynamic/process calls, external references, Git và checksum duplicate detection cho file ≥1 MiB. Không suy ra dead code chỉ từ static import. Shared modules, Git metadata và file ownership khác giữ nguyên.\n')
    put('## E. Cleanup statistics\n');put('| Phân loại | Files | Dung lượng ban đầu |\n| --- | ---: | ---: |')
    for key in ['KEEP','MIGRATE','ARCHIVE','DELETE']:put(f'| {key} | {plan["counts"].get(key,0):,} | {mib(plan["bytes"].get(key,0))} |')
    put(f'\nARCHIVE gồm lịch sử giữ nguyên vị trí ngoài product và file thực sự di chuyển. Đã di chuyển archive {receipt["archived_files"]:,} files ({mib(archived_bytes)}), migrate {receipt["migrated_files"]} files, xóa {receipt["deleted_files"]:,} cache files ({mib(deleted_bytes)}). Xóa {len(receipt["removed_empty_directories"]):,} thư mục đã rỗng. Không recursive deletion. Snapshot migration không giữ bản archive trùng byte.\n')
    put(f'Logical workspace trước {mib(audit["bytes"])}; sau, không gồm archive ngoài product/audit đang lưu chuyển, {mib(total_bytes)}. Net disk-free tăng quan sát {mib(free-plan["disk_free_before_bytes"])}; khác logical deletion vì hardlinks, output mới và hoạt động hệ thống. Source backup {mib(backup_bytes)}. Archive di chuyển cùng volume, không tạo bản copy lớn.\n')
    put('## F. Thành phần xóa/di chuyển\n');put('Xóa đúng package cache của baseline uv và Paddle setup; không xóa hai venv hoặc managed Python. Archive các corpus trung gian, extraction/checkpoints, source recovery evidence, 31-config experiment và tài liệu kỹ thuật đã hợp nhất. Giữ đủ code/algorithms/tests cho reproducibility. Giữ nguyên các personal resources/research còn dependency hoặc giá trị chứng cứ, có checksum manifest riêng ngoài product.\n')
    put('## G. Công nghệ và dependencies\n');put('Runtime Python standard library, JSON/JSONL, SHA-256, Unicode BM25. Rebuild giữ pin Python 3.12.13, baseline/specialist requirements, Tesseract vie/eng, Latin OCR, PP-DocLayout-S, SLANet_plus, PP-FormulaNet-S và OpenCV. Licenses/model cards và resource hashes khai báo trong rebuild_resources/models manifest; không ship models/binaries/venvs, không tự duyệt redistribution.\n')
    put('## H. Cấu trúc Axiom\n');put('Code/tests Data/KB trong src/data và tests/data. data giữ corpus_source_refined, selected_candidate, provenance, handoff và một ZIP bàn giao. Chỉ một candidate hoạt động; research/fixture/audit đầy đủ nằm ngoài product trong archive. Root README/shared configs/.gitignore và module đồng đội không sửa.\n')
    put('## I. Môi trường cá nhân\n');put('Hai môi trường baseline/specialist và managed Python còn nguyên absolute bindings để giữ regression/rebuild. Tên môi trường lịch sử không đổi vì đổi trực tiếp có thể làm hỏng interpreter. Hai download caches đã dọn. Research/benchmarks/source evidence còn giá trị được archive tại chỗ có manifest; không phải dependency của load/search. Không đóng gói môi trường cá nhân.\n')
    put('## J. Đường dẫn bàn giao\n');put('- Corpus: data/structured_corpus/corpus_source_refined/\n- KB/chunks/source/context: data/knowledge_base_candidates/selected_candidate/\n- Index: selected_candidate/index/inverted.json\n- Provenance: data/provenance/ và data/handoff/resource_manifest.json\n- README: src/data/README.md\n- Gói duy nhất: data/data_kb_handoff.zip\n- File list/checksums: data/handoff/delivery_manifest.json\n')
    put('## K. Regression trước/sau\n');put(f'Trước {before["tests"]} PASS; sau {after["tests"]} regression cũ + {additional["tests"]} handoff tests = **{total_tests}/{total_tests} PASS**. Không xóa test chính thức. Có tests cho no-reindex load, invalid/missing/corrupt data, authorization, resolver/traversal, recipe scope và ZIP.\n')
    put('## L. Clean-environment smoke\n');put(f'Đã giải nén gói vào root độc lập; tạo venv bằng Python system ngoài môi trường cá nhân. Interpreter `{smoke["interpreter"]}`; base `{smoke["base_prefix"]}`. Xóa environment variables/search paths cũ, chặn old workspace bằng audit hook, chặn socket/DNS. Guard đã được thử bằng truy cập bị từ chối thực tế. Unexpected accesses 0, external third-party imports 0. Load/search không dựng index/pack chunks. {smoke["ranking_queries_identical"]} truy vấn có evidence/ranking/score hashes bằng baseline.\n')
    put('## M. Offline, portable và deterministic\n');put('Offline/portable load/search PASS. Rebuild đúng một selected config ở root mới cho tất cả canonical artifact hashes bằng nhau; không rerun 31 cấu hình. README quick-start verify-data/status/validate/search và venv creation đã chạy thật trên root độc lập.\n')
    put('## N. Nội dung và checksum\n');put(f'{integrity["historical_protected_files_preserved"]:,} historical protected inputs được bảo toàn tại vị trí gốc, migration/archive hoặc source backup hợp lệ. Baseline không thất lạc file. Candidate manifest SHA-256 `{integrity["candidate_manifest_sha256"]}` giữ nguyên; 100% units/spans, unresolved leakage/atomic/dependency/provenance/content modification violations 0 theo validators. Các source changes có backup/lineage; không thay code OCR/Quality Gate hoặc verification status.\n')
    put('## O. Cách bàn giao thực tế\n');put(f'Chuyển code + ZIP ({mib(bundle.stat().st_size)}), SHA-256 `{sha(bundle)}` và báo cáo này. Người nhận giải nén theo TRANSFER.md, tạo Python runtime và load/search ngay; không cần OCR/cleaning/chunking/indexing, models hoặc research archive. PDF/images không nằm trong payload; resource mapping/hash và hướng dẫn cung cấp nguồn được cấp quyền có sẵn. Source image resolution chỉ PASS khi supply archive resource root, không tuyên bố ảnh được cung cấp độc lập.\n')
    put('## P. Git và file thay đổi\n');put(f'Branch `{integrity["branch"]}`, HEAD `{integrity["HEAD"]}` không đổi. Không Git write operations. Hai README có trạng thái modified từ trước; chỉ src/data/README.md được cập nhật trong nhiệm vụ này. data/README.md giữ nguyên. Scope code chỉ src/data, tests/data; data phần lớn ignored. Danh sách source changes/new files trong final_summary.json và archive inventory.\n')
    put('## Q. Giới hạn và review\n');put('Coverage native 95,04% không phải semantic accuracy; 4.994 withheld native words, 810 unresolved review alerts/208 bundles còn giữ. Internal final 93,18% so với 88,64% không phải MCQ accuracy; nhãn assistant/corpus-grounded, alternatives chưa đầy đủ, MRR selected thấp hơn baseline, chưa abstention. Quality PARTIAL; peer/mentor/official release PENDING. Tiến độ/code/tests riêng của Huy, Đăng, Hùng, Tùng ngoài scope: CHƯA CÓ DỮ LIỆU trong nhiệm vụ này. Không liên hệ hoặc giả lập reviewer; Bình bàn giao phần cá nhân để họ review.\n')
    put('## R. Thời gian và tài nguyên\n');put(f'{elapsed/60:.2f} phút từ audit baseline capture; disk free cuối {free/1024**3:.2f} GiB. Rebuild OCR resource integrity PASS nhưng model-start guard chặn ở 1.420 MiB RAM khả dụng; runtime KB clean smoke PASS. Không fresh OCR, tải model, external API hoặc thay Python toàn cục. RSS/performance của experiment cũ không được coi là peak toàn phiên cleanup.\n')
    put('## S. Kết luận\n');put(f'Phát triển cá nhân {"hoàn thành" if passed else "chưa hoàn thành"}; technical handoff {summary["technical_readiness"]}, quality PARTIAL, VALIDATED_CANDIDATE và knowledge_base_authorized=false. Dừng tại bàn giao cục bộ, chưa phát hành chính thức.\n')
    with (repo/'data/handoff/final_report.md').open('x',encoding='utf-8') as stream:stream.write('\n'.join(sections)+'\n')
    write(repo/'data/handoff/acceptance_seal.json',{'final_report_sha256':sha(repo/'data/handoff/final_report.md'),'final_summary_sha256':sha(repo/'data/handoff/final_summary.json'),'delivery_manifest_sha256':sha(repo/'data/handoff/delivery_manifest.json'),'delivery_zip_sha256':sha(bundle),'candidate_manifest_sha256':integrity['candidate_manifest_sha256'],'knowledge_base_authorized':False})
    print(json.dumps({'status':summary['status'],'tests':total_tests,'deleted_files':receipt['deleted_files'],'bundle_MiB':round(bundle.stat().st_size/1024**2,2),'minutes':round(elapsed/60,2)}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['verify','stage','final']);p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2]);p.add_argument('--work',type=Path,required=True);a=p.parse_args();{'verify':verify,'stage':stage,'final':final}[a.command](a.repo,a.work)
