"""Prepare a reference-free extraction run from the preserved portable recipe."""
import argparse,json,os,re
from pathlib import Path
from configuration import load_config,validate,MODULE_ROOT
from ocr_pipeline.storage import sha,canonical

def prepare(output,recipe_path):
    from production import PAGES,BASE
    recipe=json.loads(recipe_path.read_text(encoding='utf-8'));template=recipe_path.parent/'production_template.json'
    if sha(template)!=recipe['template_sha256']:raise ValueError('Portable production template changed')
    config,_=load_config(template);repo=MODULE_ROOT.parents[1];pdf=repo/'data/raw/Data-AI4I-Hackathon.pdf'
    if recipe['pages']!=PAGES or sha(pdf)!=recipe['source_hash']:raise ValueError('Rebuild source/page scope mismatch')
    if config['access_policy'].get('denied_pages_by_source',{}).get(recipe['source_hash']):raise ValueError('Authorized production scope changed')
    validate(config,True)
    if output.exists():raise FileExistsError('Use a fresh rebuild output root')
    output=output.resolve()
    if not output.is_relative_to(BASE) or output==BASE:raise ValueError('Use a fresh run under data/production_extraction/')
    files={}
    for base in [MODULE_ROOT,repo/'tests/data']:
        files.update({str(p.resolve()):sha(p) for p in base.rglob('*') if p.is_file() and '__pycache__' not in p.parts})
    output.mkdir(parents=True)
    with (output/'production_config.json').open('x',encoding='utf-8') as stream:json.dump(config,stream,ensure_ascii=False,indent=2)
    manifest={'purpose':'Production extraction for cleaning/review only; no evaluation, tuning or KB authorization','pages':PAGES,'source_pdf':str(pdf),'source_hash':recipe['source_hash'],'files':files,'config_sha256':sha(output/'production_config.json'),'config_hash':canonical(config),'released_source_pages':recipe['released_source_pages'],'inherited_candidate_sha256':recipe['inherited_candidate_sha256'],'benchmark_config_sha256':recipe['benchmark_config_sha256'],'blocked_reference_roots':config['access_policy']['annotation_roots'],'source_review_input':False,'automatic_readiness':'NO_GO','knowledge_base_authorized':False,'portable_recipe_sha256':sha(recipe_path),'original_production_config_sha256':recipe['original_production_config_sha256']}
    with (output/'production_manifest.json').open('x',encoding='utf-8') as stream:json.dump(manifest,stream,ensure_ascii=False,indent=2)
    print('Prepared extraction recipe; no OCR or benchmark references were read')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--recipe',type=Path,default=MODULE_ROOT.parents[1]/'data/handoff/rebuild_inputs/recipe.json');args=parser.parse_args();prepare(args.output,args.recipe)
