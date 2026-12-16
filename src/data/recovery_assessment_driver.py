"""Reuse the sealed assessment implementation with an explicit review file."""
import argparse
from pathlib import Path
import recovery_assessment as base
from ocr_pipeline.storage import read_json,sha

def run(command,corpus,reviews,previous=None):
    binding=read_json(corpus/'recovery_seal.json')['implementation_and_reviews']
    if binding.get(str(reviews.resolve()))!=sha(reviews):raise ValueError('Assessment reviews are not the corpus-bound review input')
    original_read,original_sha,original_save=base.read_json,base.sha,base.save;legacy=(base.WORK/'source_reviews_refined.json').resolve()
    def selected_read(path):return original_read(reviews if Path(path).resolve()==legacy else path)
    def selected_sha(path):return original_sha(reviews if Path(path).resolve()==legacy else path)
    def selected_save(path,value):
        if Path(path).name=='assessment_seal.json':
            value['effective_reviews_path']=str(reviews.resolve());value['implementation'][str(Path(__file__).resolve())]=original_sha(__file__)
        return original_save(path,value)
    try:
        base.read_json=selected_read;base.sha=selected_sha;base.save=selected_save
        if command=='analyze':base.analyze(corpus,previous)
        else:
            seal=original_read(corpus/'assessment_seal.json')
            if seal['effective_reviews_path']!=str(reviews.resolve()):raise ValueError('Assessment review path changed')
            base.verify_assessment(corpus)
    finally:base.read_json=original_read;base.sha=original_sha;base.save=original_save
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['analyze','validate']);p.add_argument('--corpus',required=True,type=Path);p.add_argument('--reviews',required=True,type=Path);p.add_argument('--previous',type=Path);a=p.parse_args();run(a.command,a.corpus.resolve(),a.reviews.resolve(),a.previous.resolve() if a.previous else None)
