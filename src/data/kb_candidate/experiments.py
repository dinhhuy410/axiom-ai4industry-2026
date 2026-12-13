"""Bounded resumable development selection and sealed final evaluation."""
from pathlib import Path
import gc,json,shutil,time,threading,statistics,random
import psutil
from .common import read,lines,write,write_lines,digest,file_sha,inventory,verify_files,canonical
from .chunking import initial_configs,pack,validate_chunks
from .lexical import BM25,supported_phrases
from .metrics import evaluate

def guard(root):
    ram=psutil.virtual_memory().available;free=shutil.disk_usage(root).free
    if ram<384*1024**2 or free<512*1024**2:raise RuntimeError('Candidate resource guard: insufficient RAM/disk')
    return {'available_ram_bytes':ram,'disk_free_bytes':free}

class Monitor:
    def __enter__(self):
        self.peak=0;self.low=psutil.virtual_memory().available;self.done=threading.Event();self.process=psutil.Process()
        def sample():
            while not self.done.is_set():
                self.peak=max(self.peak,self.process.memory_info().rss);self.low=min(self.low,psutil.virtual_memory().available);self.done.wait(.05)
        self.thread=threading.Thread(target=sample,daemon=True);self.thread.start();return self
    def __exit__(self,*args):self.done.set();self.thread.join();self.peak=max(self.peak,self.process.memory_info().rss)

def identity(root):
    files=inventory(Path(__file__).parent)
    for name in ['kb_candidate_cli.py','kb_candidate_report.py']:files[name]=file_sha(Path(__file__).parent.parent/name)
    return {'corpus':read(root/'preflight.json')['corpus_hash'],'dataset_seal':file_sha(root/'dataset_seal.json'),'implementation':digest(files),'canonical_collection':file_sha(root/'canonical_collection.jsonl')}

def trial(root,units,questions,config,run_identity):
    cid='config_'+digest(config)[:16];base=root/'experiments'/cid
    if base.exists():
        attempts=sorted(base.glob('attempt-*'))
        for folder in reversed(attempts):
            if (folder/'checkpoint.json').exists():
                seal=read(folder/'checkpoint.json')
                if seal['identity']!=run_identity or seal['configuration_sha256']!=digest(config):raise ValueError('Stale experiment identity')
                verify_files(folder,seal['files']);return read(folder/'metrics.json')
        number=len(attempts)+1
    else:number=1
    resources=guard(root);folder=base/('attempt-'+str(number).zfill(4));folder.mkdir(parents=True)
    with Monitor() as mon:
        begin=time.perf_counter();chunks=pack(units,config);integrity=validate_chunks(units,chunks,config);index=BM25(chunks,config);build_seconds=time.perf_counter()-begin
        encoded=canonical(index.payload());chunk_bytes=sum(len(canonical(c).encode('utf-8'))+1 for c in chunks);artifact_size=len(encoded.encode('utf-8'))+chunk_bytes
        begin=time.perf_counter();loaded=BM25.from_payload(json.loads(encoded));load_seconds=time.perf_counter()-begin
        if index.search('truyền thông RS-485',10)!=loaded.search('truyền thông RS-485',10):raise ValueError('Index round-trip ranking mismatch')
        evaluation,rows=evaluate(index,chunks,units,questions,config)
    result={'configuration_id':cid,'configuration':config,'integrity':integrity,'development':evaluation,'build_seconds':build_seconds,'index_load_seconds':load_seconds,'peak_python_rss_bytes':mon.peak,'minimum_observed_available_ram_bytes':mon.low,'estimated_serialized_chunks_and_index_bytes':artifact_size,'resources_before':resources,'chunk_content_digest':digest(chunks),'index_content_digest':digest(index.payload())}
    write(folder/'configuration.json',config);write(folder/'metrics.json',result);write_lines(folder/'query_results.jsonl',rows)
    write(folder/'checkpoint.json',{'identity':run_identity,'configuration_sha256':digest(config),'files':inventory(folder),'state':'COMPLETE'})
    print(cid,config['strategy'],config['target'],config['tokenizer'],'budget_complete',round(evaluation['metrics']['budget_complete_evidence_recall'],4),flush=True)
    del chunks,index,loaded,encoded;gc.collect();return result

def preference(result):
    m=result['development']['metrics'];c=result['configuration'];simplicity={'fixed':0,'recursive':1,'semantic':2,'structure':3,'adaptive':4,'sliding':5}
    return (-m['budget_complete_evidence_recall'],-m['evidence_recall@5'],-m['evidence_recall@10'],-m['mrr@10'],-m['evidence_density'],round(m['context_length']/32),simplicity[c['strategy']],c['tokenizer']!='unicode',c['overlap'],result['estimated_serialized_chunks_and_index_bytes'],result['configuration_id'])

def run(root):
    from .dataset import freeze
    freeze(root);units=lines(root/'canonical_collection.jsonl');questions=lines(root/'development_questions.jsonl');run_identity=identity(root)
    results=[trial(root,units,questions,c,run_identity) for c in initial_configs()]
    top=sorted(results,key=preference)[:3];extra=[];phrases=supported_phrases(units)
    for result in top:
        for tokenizer,fold in [('technical',False),('technical_phrases',False),('unicode',True)]:
            extra.append(dict(result['configuration'],tokenizer=tokenizer,accent_fold=fold,phrases=phrases if tokenizer=='technical_phrases' else []))
        c=dict(result['configuration']);c['target']=192 if c['target']<=256 else 384;c['soft_maximum']=round(c['target']*1.5) if c['strategy']=='adaptive' else c['target'];extra.append(c)
    known={digest(r['configuration']) for r in results}
    for c in extra:
        if digest(c) not in known:results.append(trial(root,units,questions,c,run_identity));known.add(digest(c))
    if len(results)>31:raise ValueError('Bounded experiment budget exceeded')
    selected=sorted(results,key=preference)[0]
    value={'selection_status':'PROVISIONAL','configuration_id':selected['configuration_id'],'configuration':selected['configuration'],'identity':run_identity,'development_metrics':selected['development'],'tested_configurations':len(results),'selection_policy':'integrity, budget complete recall, ER5/10, MRR10, density, context efficiency; retrieval ties resolved by maintainability; measured performance reported separately','limitations':['Assistant-authored corpus-grounded dataset','No independent graded relevance labels','No official team tokenizer/index serialization contract'],'knowledge_base_authorized':False}
    if (root/'selection.json').exists():
        if read(root/'selection.json')!=value:raise ValueError('Frozen selection mismatch')
    else:write(root/'selection.json',value)
    if not (root/'development_comparison.json').exists():write(root/'development_comparison.json',results)
    return value

def final_evaluation(root):
    selection=read(root/'selection.json')
    if selection['identity']!=identity(root):raise ValueError('Implementation changed after selection')
    path=root/'final_evaluation.json'
    if path.exists():
        saved=read(path)
        if saved['selection_sha256']!=file_sha(root/'selection.json'):raise ValueError('Final selection seal mismatch')
        return saved
    seal=read(root/'dataset_seal.json');verify_files(root,seal['files']);questions=lines(root/'final_questions.jsonl');units=lines(root/'canonical_collection.jsonl');outputs={};allrows={}
    baseline=next(c for c in initial_configs() if c['strategy']=='fixed' and c['target']==256)
    for label,config in [('selected',selection['configuration']),('predeclared_fixed256_baseline',baseline)]:
        chunks=pack(units,config);index=BM25(chunks,config);outputs[label],allrows[label]=evaluate(index,chunks,units,questions,config);del chunks,index;gc.collect()
    pairs=[(a['budget_complete_evidence_recall'],b['budget_complete_evidence_recall']) for a,b in zip(allrows['selected'],allrows['predeclared_fixed256_baseline']) if a['answerable']];rng=random.Random(71);deltas=sorted(statistics.mean(a-b for a,b in rng.choices(pairs,k=len(pairs))) for _ in range(2000))
    result={'selection_sha256':file_sha(root/'selection.json'),'final_dataset_sha256':file_sha(root/'final_questions.jsonl'),'results':outputs,'paired_budget_complete_delta':{'point':statistics.mean(a-b for a,b in pairs),'bootstrap_95_percent_interval':[deltas[50],deltas[1949]],'limitation':'Question-level descriptive bootstrap; shared-topic dependence can widen actual uncertainty'},'tuning_after_final':False}
    write_lines(root/'final_selected_query_results.jsonl',allrows['selected']);write_lines(root/'final_baseline_query_results.jsonl',allrows['predeclared_fixed256_baseline']);write(path,result);return result
