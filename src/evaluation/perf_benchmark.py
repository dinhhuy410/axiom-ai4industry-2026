"""Evaluation only: sequential loopback HTTP, no label data sent to runtime."""
import argparse
import hashlib
import http.client
import json
import math
import statistics
import time
from pathlib import Path
from .live_runner import clipboard

TYPES = {"single_choice", "multiple_choice", "true_false"}
LIMIT = 65536

def validate(questions, labels):
    if not questions or not labels:
        raise ValueError("Nonempty questions and labels required")
    by_id = {}
    for l in labels:
        if not isinstance(l, dict) or not isinstance(l.get("id"), str) or l["id"] in by_id:
            raise ValueError("Invalid or duplicate label id")
        if set(l) - {"id", "choices", "label_source"}:
            raise ValueError("Unexpected label field")
        by_id[l["id"]] = l.get("choices")
    seen = set()
    for q in questions:
        if not isinstance(q, dict) or set(q) != {"id","stem","question_type","options","attachments"}:
            raise ValueError("Questions must have exactly the unlabelled v2 fields")
        ident, kind, opts = q["id"], q["question_type"], q["options"]
        if not isinstance(ident,str) or not ident.strip() or ident in seen or ident not in by_id:
            raise ValueError("Missing or duplicate question id/label")
        if kind not in TYPES or not isinstance(q["stem"],str) or not q["stem"].strip() or q["attachments"] != []:
            raise ValueError("Unsupported question")
        if not isinstance(opts,dict) or len(opts)<2 or any(not isinstance(k,str) or not k or not isinstance(v,str) or not v.strip() for k,v in opts.items()):
            raise ValueError("Invalid options")
        if len(set(opts.values())) != len(opts):
            raise ValueError("Ambiguous option text")
        gold=by_id[ident]
        if not isinstance(gold,list) or not gold or any(not isinstance(k,str) or k not in opts for k in gold) or len(set(gold))!=len(gold):
            raise ValueError("Invalid gold choices")
        if kind!="multiple_choice" and len(gold)!=1:
            raise ValueError("Wrong gold cardinality")
        clipboard(q)
        seen.add(ident)
    if seen != set(by_id):
        raise ValueError("Unmatched label rows")
    return by_id

def permute(q, gold):
    # TF clipboard has no label order; repeat it as a semantic control.
    if q["question_type"]=="true_false":
        return q, gold
    keys=list(q["options"])
    moved=keys[1:]+keys[:1]
    opts={new:q["options"][old] for new,old in zip(keys,moved)}
    remapped=[new for new,old in zip(keys,moved) if old in gold]
    return {**q,"options":opts},remapped

def number(value):
    return type(value) in (int,float) and math.isfinite(value) and value>=0

def request(q, port, ident):
    started=time.monotonic()
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=65)
    row={"status":"ERROR","choices":[],"evidence_ids":[],"reason":"receiver_error"}
    try:
        body=json.dumps({"id":ident,"text":clipboard(q)},ensure_ascii=False).encode("utf-8")
        conn.request("POST","/answer",body=body,headers={"Content-Type":"application/json"})
        response=conn.getresponse()
        raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError("Oversized response")
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("id")!=ident:
            raise ValueError("Unexpected response identity")
        if number(data.get("elapsed_ms")):
            row["server_elapsed_ms"]=data["elapsed_ms"]
        if isinstance(data.get("performance"),dict):
            row["performance"]={k:v for k,v in data["performance"].items() if number(v)}
        if response.status!=200 or data.get("status")!="OK":
            reason=data.get("reason") or data.get("error_code") or "http_error"
            row["reason"]=reason if isinstance(reason,str) else "invalid_error"
        else:
            if data.get("question_type")!=q["question_type"]:
                raise ValueError("Unexpected question type")
            choices=data.get("choices")
            texts=data.get("answer_texts")
            if not isinstance(choices,list) or not choices or any(not isinstance(x,str) for x in choices) or len(set(choices))!=len(choices):
                raise ValueError("Invalid choices")
            if q["question_type"]=="true_false":
                if choices not in (["A"],["B"]) or texts != (["Đúng"] if choices==["A"] else ["Sai"]):
                    raise ValueError("Invalid TF semantic answer")
                choices=[k for k,v in q["options"].items() if v.strip().casefold()==texts[0].casefold()]
            elif any(k not in q["options"] for k in choices) or texts != [q["options"][k] for k in choices]:
                raise ValueError("Inconsistent answer text")
            if q["question_type"]!="multiple_choice" and len(choices)!=1:
                raise ValueError("Invalid answer cardinality")
            if not choices or any(k not in q["options"] for k in choices) or choices!=[k for k in q["options"] if k in choices]:
                raise ValueError("Invalid choice order")
            evidence=data.get("evidence_ids")
            if not isinstance(evidence,list) or any(not isinstance(x,str) or not x.strip() for x in evidence):
                raise ValueError("Invalid evidence ids")
            row.update(status="OK",choices=choices,evidence_ids=evidence,reason=None)
    except TimeoutError:
        row.update(reason="receiver_timeout")
    except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
        row.update(reason="receiver_error")
    finally:
        conn.close()
    row["latency_ms"]=round((time.monotonic()-started)*1000,3)
    if row["latency_ms"]>=60000:
        row.update(status="ERROR",choices=[],evidence_ids=[],reason="client_deadline")
    return row

def summary(rows):
    if not rows:
        return {"total":0,"accuracy":None}
    times=sorted(r["latency_ms"] for r in rows)
    correct=sum(r["correct"] for r in rows)
    return {"total":len(rows),"correct":correct,"accuracy":correct/len(rows),
            "errors":sum(r["status"]!="OK" for r in rows),
            "timeouts":sum(any(k in (r.get("reason") or "").lower() for k in ("timeout","deadline","late_")) for r in rows),
            "format_valid":sum(r["status"]=="OK" for r in rows),
            "evidence_present":sum(bool(r["evidence_ids"]) for r in rows),
            "within_20s":sum(t<=20000 for t in times),
            "within_60s":sum(t<60000 for t in times),
            "mean_ms":round(statistics.mean(times),3),"median_ms":round(statistics.median(times),3),
            "p95_ms":times[math.ceil(0.95*len(times))-1],"max_ms":times[-1]}

def benchmark(questions,labels,*,port=8000,variant="both",repeats=1,on_row=None):
    gold=validate(questions,labels)
    if variant not in ("original","permuted","both") or type(repeats) is not int or not 1<=repeats<=10:
        raise ValueError("Invalid variant/repeats")
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError("Invalid loopback port")
    variants=("original","permuted") if variant=="both" else (variant,)
    rows=[]
    for repeat in range(1,repeats+1):
        for v in variants:
            for idx,q in enumerate(questions,1):
                expected=gold[q["id"]]
                current=q
                if v=="permuted":
                    current,expected=permute(q,expected)
                ident=f"bench-{repeat}-{v}-{idx}-{q['id']}"
                r=request(current,port,ident)
                r.update(id=q["id"],variant=v,repeat=repeat,question_type=q["question_type"],
                         semantic_repeat=v=="permuted" and q["question_type"]=="true_false",
                         expected_choices=expected,
                         correct=r["status"]=="OK" and set(r["choices"])==set(expected))
                rows.append(r)
                if on_row:
                    on_row(r)
    return {"summary":summary(rows),"by_variant":{v:summary([r for r in rows if r["variant"]==v]) for v in variants},
            "by_type":{k:summary([r for r in rows if r["question_type"]==k]) for k in sorted(TYPES)},"rows":rows,
            "notes":"Public dev only; TF permuted is a semantic repeat. Evidence presence is not relevance. All errors count as incorrect."}

def load_jsonl(path):
    def no_duplicates(pairs):
        result={}
        for k,v in pairs:
            if k in result:
                raise ValueError("Duplicate JSON key")
            result[k]=v
        return result
    raw=Path(path).read_bytes()
    return [json.loads(line,object_pairs_hook=no_duplicates) for line in raw.decode("utf-8-sig").splitlines() if line.strip()],hashlib.sha256(raw).hexdigest()

def check_ready(port):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        conn.request("GET","/ready")
        response=conn.getresponse()
        data=json.loads(response.read(LIMIT))
        if response.status!=200 or data.get("ready") is not True or data.get("busy") is not False:
            raise RuntimeError("Server not ready or busy")
    finally:
        conn.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--questions",required=True,type=Path)
    p.add_argument("--labels",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--name",required=True)
    p.add_argument("--server-commit",required=True,help="Operator-declared running server commit")
    p.add_argument("--config",default="default",help="Operator-declared hardware and runtime settings")
    p.add_argument("--port",type=int,default=8000)
    p.add_argument("--variant",choices=("original","permuted","both"),default="both")
    p.add_argument("--repeats",type=int,default=1)
    a=p.parse_args()
    if a.output.exists():
        p.error("Refusing to overwrite existing report")
    qs,qsha=load_jsonl(a.questions)
    ls,lsha=load_jsonl(a.labels)
    validate(qs,ls)
    check_ready(a.port)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    def progress(r):
        print(f"{r['repeat']} {r['variant']} {r['id']}: {'CORRECT' if r['correct'] else r['status']+' WRONG'} {r['latency_ms']/1000:.3f}s",flush=True)
    result=benchmark(qs,ls,port=a.port,variant=a.variant,repeats=a.repeats,on_row=progress)
    result["metadata"]={"name":a.name,"server_commit_declared":a.server_commit,"config_declared":a.config,
                        "questions_sha256":qsha,"labels_sha256":lsha,"port":a.port,
                        "started_ready":True,"repeats":a.repeats,"variant":a.variant}
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result["summary"],ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
