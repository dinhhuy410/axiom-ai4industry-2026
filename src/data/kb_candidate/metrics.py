"""Evidence-group retrieval metrics and atomic source-aware context budgeting."""
from collections import defaultdict
import statistics,time
from .common import length

def covered(group,ids):return any(set(a)<=ids for a in group['alternatives'])
def chunk_units(chunk):return set(chunk['canonical_unit_ids'])|set(chunk['support_unit_ids'])
def context_atoms(unit):
    if unit['canonical_parts'] is not None:
        return [(('cell',p['block_id']),p['text']) for p in unit['canonical_parts']]
    return [(('unit',unit['unit_id']),unit['canonical_text'])]

def budget_context(ranked,chunks,byid,budget):
    selected=set();atoms={};considered=0;repeated=0;oversized_skips=0
    for cid,_ in ranked:
        chunk=chunks[cid];uids=list(dict.fromkeys(chunk['canonical_unit_ids']+chunk['support_unit_ids']));considered+=len(uids);repeated+=sum(i in selected for i in uids)
        new={key:text for uid in uids for key,text in context_atoms(byid[uid]) if key not in atoms}
        # Whole chunks/rows/formulas remain intact; never truncate to meet budget.
        if sum(length(t) for t in list(atoms.values())+list(new.values()))>budget:oversized_skips+=1;continue
        atoms.update(new);selected.update(uids)
    return selected,{'context_length':sum(length(t) for t in atoms.values()),'context_redundancy_rate':repeated/considered if considered else 0,'budget_skipped_chunks':oversized_skips,'context_unit_ids':sorted(selected)}

def measure_question(question,ranked,chunks,byid,budget):
    groups=question['required_evidence_groups'];row={'question_id':question['question_id'],'category':question['category'],'answerability':question['answerability'],'retrieved_chunk_ids':[cid for cid,_ in ranked[:10]],'retrieved_count':len(ranked)}
    ids,context=budget_context(ranked,chunks,byid,budget);row.update(context)
    if not groups:
        row.update({'answerable':False,'nonempty_result':bool(ranked),'abstention_policy':'NOT_IMPLEMENTED; lexical scores cannot establish answerability'});return row
    row['answerable']=True
    for k in (3,5,10):
        prefix=ranked[:k];union=set().union(*(chunk_units(chunks[cid]) for cid,_ in prefix)) if prefix else set();count=sum(covered(g,union) for g in groups)
        row['hit_rate@'+str(k)]=float(count>0);row['evidence_recall@'+str(k)]=count/len(groups);row['complete_evidence_recall@'+str(k)]=float(count==len(groups))
        row['precision@'+str(k)]=sum(any(covered(g,chunk_units(chunks[cid])) for g in groups) for cid,_ in prefix)/k
    ranks=[n for n,(cid,_) in enumerate(ranked[:10],1) if any(covered(g,chunk_units(chunks[cid])) for g in groups)];row['mrr@10']=1/min(ranks) if ranks else 0
    count=sum(covered(g,ids) for g in groups);row['budget_evidence_recall']=count/len(groups);row['budget_complete_evidence_recall']=float(count==len(groups))
    gold={i for g in groups for a in g['alternatives'] for i in a};goldspans={s['word_id'] for i in gold for s in byid[i]['source_spans']};contextspans={s['word_id'] for i in ids for s in byid[i]['source_spans']}
    row['evidence_density']=len(goldspans&contextspans)/len(contextspans) if contextspans else len(gold&ids)/len(ids) if ids else 0
    return row

def aggregate(rows):
    answerable=[r for r in rows if r['answerable']];missing=[r for r in rows if not r['answerable']]
    numeric=['hit_rate@'+str(k) for k in (3,5,10)]+['evidence_recall@'+str(k) for k in (3,5,10)]+['complete_evidence_recall@'+str(k) for k in (3,5,10)]+['precision@'+str(k) for k in (3,5,10)]+['mrr@10','budget_evidence_recall','budget_complete_evidence_recall','evidence_density','context_length','context_redundancy_rate']
    return {'questions':len(rows),'answerable_denominator':len(answerable),'missing_evidence_denominator':len(missing),'metrics':{k:statistics.mean(r[k] for r in answerable) if answerable else None for k in numeric},'missing_evidence':{'nonempty_results':sum(r['nonempty_result'] for r in missing),'abstention_accuracy':'NOT_EVALUATED; no score threshold calibrated'},'ndcg@10':'NOT_EVALUATED; no independent graded relevance judgments'}

def evaluate(index,chunks,units,questions,config):
    bychunk={c['chunk_id']:c for c in chunks};byid={u['unit_id']:u for u in units};rows=[];latencies=[]
    for q in questions:
        start=time.perf_counter();ranked=index.search(q['query'],50);latencies.append((time.perf_counter()-start)*1000)
        rows.append(measure_question(q,ranked,bychunk,byid,config['context_budget']))
    result=aggregate(rows);categories=defaultdict(list)
    for row in rows:categories[row['category']].append(row)
    result['categories']={k:aggregate(v) for k,v in categories.items()};latencies.sort();result['latency_ms']={'p50':statistics.median(latencies) if latencies else 0,'p95':latencies[min(len(latencies)-1,int(.95*len(latencies)))] if latencies else 0,'queries':len(latencies)}
    result['budget_policy']={'budget':config['context_budget'],'retrieval_depth':50,'top_k_metrics':[3,5,10],'dedup':'canonical unit IDs and exact canonical cell block IDs/source spans','atomic_truncation':False,'precision_denominator':'requested k; missing results count as zero','mrr_relevance':'any complete annotated evidence group in one chunk'}
    return result,rows


# Dataset isolation and resumable validation checkpoints.
from pathlib import Path
import gc,json,shutil,threading
import psutil
from .common import read,write,write_lines,digest,inventory,verify_files,canonical
from .chunking import pack,validate_chunks
from .lexical import BM25

def evidence_ids(question):
    return {i for g in question['required_evidence_groups'] for a in g['alternatives'] for i in a}

def check_split(dev,final):
    def keys(qs):return {('u',i) for q in qs for i in evidence_ids(q)}|{('w',s['word_id']) for q in qs for e in q['evidence'] for s in e['source_spans']}|{('p',e['pdf_page']) for q in qs for e in q['evidence']}
    if keys(dev)&keys(final):raise ValueError('Evidence/topic split leakage')
    return True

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
