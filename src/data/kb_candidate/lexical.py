"""Separate Unicode search tokens from immutable canonical evidence."""
import re,unicodedata
from collections import Counter,defaultdict
from .common import digest

TECH=re.compile(r'(?:\d{1,3}\.){3}\d{1,3}|0[xX][0-9A-Fa-f]+|[A-Za-z0-9À-ỹµμΩ]+(?:[-/][A-Za-z0-9À-ỹµμΩ]+)+|[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?(?:[A-Za-zµμΩ°]+(?:/[A-Za-z]+)?)?|[^\W_]+(?:[-_][^\W_]+)*|[±≤≥Ωµμ]',re.UNICODE)
UNITS=re.compile(r'^(?:[kMGmunµμ]?V|[kMGmunµμ]?A|[kMGmunµμ]?Hz|[kMGmunµμ]?bit/s|[kMGmunµμ]?B|Ω)$')
def tokens(text,config):
    if config.get('accent_fold'):
        text=''.join(c for c in unicodedata.normalize('NFD',text) if unicodedata.category(c)!='Mn').replace('đ','d').replace('Đ','D')
    if config.get('tokenizer','unicode')=='unicode':base=re.findall(r'[^\W_]+',text.casefold(),re.UNICODE)
    else:
        base=[]
        for m in TECH.finditer(text):
            word=m[0];sensitive=bool(UNITS.fullmatch(word) or re.search(r'[A-Za-z].*\d|\d.*[A-Za-z]',word) or (word.isupper() and len(word)>1))
            base.append(word if sensitive else word.casefold())
    if config.get('tokenizer')=='technical_phrases':
        folded=' '.join(text.casefold().split())
        for phrase in config.get('phrases',[]):
            if re.search(r'(?<!\w)'+re.escape(phrase.casefold())+r'(?!\w)',folded):base.append('phrase:'+phrase.casefold())
    return base

def supported_phrases(units):
    candidates=['truyền thông','truyền dữ liệu','đôi dây xoắn','bus trường','điều kiện','tốc độ truyền','chiều dài','liên kết dữ liệu','thời gian thực','địa chỉ','PROFIBUS DP','PROFIBUS PA','IEC 61158','RS 485','RS 422','RS 232','CAN','Ethernet']
    corpus='\n'.join(u['canonical_text'] for u in units).casefold()
    return [p for p in candidates if p.casefold() in corpus]

class BM25:
    def __init__(self,documents,config):
        self.config=dict(config);self.ids=[d['chunk_id'] for d in documents]
        if len(self.ids)!=len(set(self.ids)):raise ValueError('Duplicate index IDs')
        self.lengths=[];self.postings=defaultdict(list)
        for n,d in enumerate(documents):
            terms=Counter(tokens(d['search_representation'],config));self.lengths.append(sum(terms.values()))
            for term,tf in terms.items():self.postings[term].append([n,tf])
        self.average=sum(self.lengths)/len(self.lengths) if self.lengths else 0
    def search(self,query,k=10):
        import math
        if k<0:raise ValueError('Negative top k')
        scores=defaultdict(float);n=len(self.ids);k1=self.config.get('k1',1.5);b=self.config.get('b',.75)
        for term in sorted(set(tokens(query,self.config))):
            posting=self.postings.get(term,[]);df=len(posting);idf=math.log(1+(n-df+.5)/(df+.5))
            for i,tf in posting:
                norm=k1*(1-b+b*self.lengths[i]/self.average) if self.average else k1
                scores[i]+=idf*tf*(k1+1)/(tf+norm)
        return [(self.ids[i],score) for i,score in sorted(scores.items(),key=lambda item:(-item[1],self.ids[item[0]]))[:k]]
    def payload(self):return {'schema':'deterministic_bm25_inverted_v1','ids':self.ids,'lengths':self.lengths,'average_length':self.average,'postings':dict(self.postings),'config':self.config}
    @classmethod
    def from_payload(cls,value):
        if value.get('schema')!='deterministic_bm25_inverted_v1' or len(value['ids'])!=len(value['lengths']) or len(set(value['ids']))!=len(value['ids']):raise ValueError('Invalid index schema/mapping')
        obj=cls.__new__(cls);obj.ids=value['ids'];obj.lengths=value['lengths'];obj.average=value['average_length'];obj.postings=value['postings'];obj.config=value['config']
        computed=[0]*len(obj.ids)
        for posting in obj.postings.values():
            if len({i for i,_ in posting})!=len(posting):raise ValueError('Duplicate posting')
            for i,tf in posting:
                if not isinstance(i,int) or not 0<=i<len(obj.ids) or not isinstance(tf,int) or tf<=0:raise ValueError('Invalid posting')
                computed[i]+=tf
        if computed!=obj.lengths or obj.average!=(sum(obj.lengths)/len(obj.ids) if obj.ids else 0):raise ValueError('Index length consistency failed')
        return obj
