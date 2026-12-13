"""Freeze internal corpus-grounded questions before candidate experiments."""
from collections import Counter,defaultdict
import random,re
from .common import read,lines,write,write_lines,digest,file_sha

def evidence_ids(question):
    return {i for g in question['required_evidence_groups'] for a in g['alternatives'] for i in a}

def freeze(root):
    if (root/'dataset_seal.json').exists():
        from .common import verify_files
        seal=read(root/'dataset_seal.json');verify_files(root,seal['files']);return seal
    units=lines(root/'canonical_collection.jsonl');byid={u['unit_id']:u for u in units};texts=lines(root/'evaluation_text_catalog.jsonl');obs=read(root/'question_observations.json');questions=[]
    tables=defaultdict(list)
    for u in units:
        if u['content_type']=='table_row':tables[u['parent_id']].append(u)
    tables=list(tables.values());formulas=[u for u in units if u['content_type']=='formula'];captions=[u for u in units if u['content_type']=='caption']
    def add(category,query,gold):
        groups=[{'alternatives':[list(dict.fromkeys([u['unit_id']]+u['dependency_unit_ids']))]} for u in gold]
        ids={i for g in groups for a in g['alternatives'] for i in a}
        ev=[{'unit_id':i,'pdf_page':byid[i]['pdf_page'],'source_spans':byid[i]['source_spans'],'image_evidence':byid[i]['image_evidence'],'verification_status':byid[i]['verification_status']} for i in sorted(ids)]
        q={'category':category,'query':query,'required_evidence_groups':groups,'evidence':ev,'answerability':'ANSWERABLE' if gold else 'MISSING_DEPLOYMENT_CONTEXT','grounding':'SOURCE_SUPPORTED' if gold and all(u['source_supported'] for u in gold) else 'CORPUS_GROUNDED' if gold else 'SYNTHETIC_UNANSWERABLE','annotation_origin':'assistant_internal_corpus_grounded','human_verified':False,'official_benchmark':False}
        q['question_id']='q_'+digest(q)[:20];questions.append(q)
    for index,category,query in obs['text_questions']:add(category,query,[byid[texts[index]['unit_id']]])
    for parent,row,query in obs['table_questions']:add('table',query,[tables[parent][row]])
    for index,query in obs['formula_questions']:add('formula',query,[formulas[index]])
    for index,query in obs['caption_questions']:add('caption_label',query,[captions[index]])
    for a,b,query in obs['multi_questions']:add('multi_evidence',query,[byid[texts[a]['unit_id']],byid[texts[b]['unit_id']]])
    for query in obs['unanswerable_questions']:add('unanswerable',query,[])
    normalized=[' '.join(re.findall(r'\w+',q['query'].casefold())) for q in questions]
    if len(normalized)!=len(set(normalized)):raise ValueError('Duplicate queries')
    near=[]
    for i,a in enumerate(normalized):
        aa=set(zip(a.split(),a.split()[1:]))
        for j in range(i):
            words=normalized[j].split();bb=set(zip(words,words[1:]));similarity=len(aa&bb)/len(aa|bb) if aa|bb else 0
            if similarity>=.8:near.append([questions[i]['question_id'],questions[j]['question_id'],similarity])
    # Shared page topics, canonical evidence, and header dependencies stay together.
    keys=[]
    for q in questions:
        values={'unit:'+i for i in evidence_ids(q)}
        values.update('page:'+str(e['pdf_page']) for e in q['evidence'])
        values.update('word:'+s['word_id'] for e in q['evidence'] for s in e['source_spans'])
        keys.append(values)
    parent=list(range(len(questions)))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    owners={}
    for n,values in enumerate(keys):
        for key in values:
            if key in owners:parent[find(n)]=find(owners[key])
            else:owners[key]=n
    components=defaultdict(list)
    for n in range(len(questions)):components[find(n)].append(n)
    total=Counter(q['category'] for q in questions);target={k:v*.6 for k,v in total.items()};groups=list(components.values());rng=random.Random(20261213);best=None
    for _ in range(3000):
        rng.shuffle(groups);chosen=[];counts=Counter()
        for group in groups:
            extra=Counter(questions[i]['category'] for i in group)
            before=sum((counts[k]-target[k])**2 for k in total);after=sum((counts[k]+extra[k]-target[k])**2 for k in total)
            if after<before:chosen+=group;counts.update(extra)
        score=sum((counts[k]-target[k])**2 for k in total)
        if best is None or score<best[0]:best=(score,set(chosen))
    dev=[q for i,q in enumerate(questions) if i in best[1]];final=[q for i,q in enumerate(questions) if i not in best[1]]
    check_split(dev,final)
    write_lines(root/'development_questions.jsonl',dev);write_lines(root/'final_questions.jsonl',final)
    summary={'questions':len(questions),'development':len(dev),'final':len(final),'categories':dict(total),'development_categories':dict(Counter(q['category'] for q in dev)),'final_categories':dict(Counter(q['category'] for q in final)),'grounding':dict(Counter(q['grounding'] for q in questions)),'near_duplicates':near,'split_policy':'seeded category stratification with whole page-topic/evidence connected components','shared_source_or_page_leakage':0,'human_verified':False,'limitations':['Assistant-authored corpus-grounded labels; no independent human review','Single annotated evidence alternatives are not exhaustive','Canonical correctness is not established by retrieval metrics'],'final_baseline':'fixed target 256 unicode overlap 0; predeclared before experiments'}
    write(root/'dataset_summary.json',summary)
    names=['development_questions.jsonl','final_questions.jsonl','dataset_summary.json','question_observations.json','evaluation_text_catalog.jsonl','canonical_collection.jsonl']
    seal={'files':{name:file_sha(root/name) for name in names},'dataset_builder_sha256':file_sha(__file__),'frozen_before_experiments':True}
    write(root/'dataset_seal.json',seal);return summary

def check_split(dev,final):
    def keys(qs):return {('u',i) for q in qs for i in evidence_ids(q)}|{('w',s['word_id']) for q in qs for e in q['evidence'] for s in e['source_spans']}|{('p',e['pdf_page']) for q in qs for e in q['evidence']}
    if keys(dev)&keys(final):raise ValueError('Evidence/topic split leakage')
    return True
