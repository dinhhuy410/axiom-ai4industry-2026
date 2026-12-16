"""Standalone local OCR CLI; extraction logic remains in the migrated runner."""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from configuration import MODULE_ROOT,load_config,validate

def pages(value):
    result=[]
    try:
        for part in value.split(','):
            ends=part.split('-')
            if len(ends)==1:result.append(int(part))
            elif len(ends)==2:
                lo,hi=map(int,ends)
                if hi<lo:raise ValueError()
                result.extend(range(lo,hi+1))
            else:raise ValueError()
        if not result or any(n<1 for n in result) or len(result)!=len(set(result)):raise ValueError()
    except ValueError:raise argparse.ArgumentTypeError('Use positive distinct pages, for example 69,102 or 1-3')
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['environment','check','validate','tests','smoke','run'])
    parser.add_argument('--snapshot',type=Path)
    parser.add_argument('--config',type=Path);parser.add_argument('--source-pdf',type=Path)
    parser.add_argument('--pages',type=pages);parser.add_argument('--output',type=Path);parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    try:
        config,_=load_config(args.config)
        if args.command=='validate':
            from ocr_pipeline.eligibility import validate_export
            if args.snapshot is None:raise ValueError('--snapshot is required for read-only eligibility validation')
            result=json.loads(args.snapshot.read_text(encoding='utf-8'));validate_export(result)
            print('PASS: canonical eligibility, source provenance and trusted export consistency');return 0
        if args.command in {'environment','check'}:
            checks=validate(config,args.command=='environment');print('PASS:',len(checks),'resource/code/dependency checks');return 0
        if args.output is None:raise ValueError('--output is required')
        output=args.output.resolve()
        # Generated output belongs outside source, tests and repository metadata.
        repo=MODULE_ROOT.parents[1]
        if output.is_relative_to(repo) and not output.is_relative_to(repo/'data'):
            raise ValueError('Inside the repository, generated output must be under data/')
        if output.is_relative_to(repo/'data/raw'):raise ValueError('Raw source directory cannot be an output')
        if args.command=='tests':
            if args.resume:raise ValueError('Tests require a fresh output')
            if output.exists() and any(output.iterdir()):raise ValueError('Tests require a fresh output directory')
            validate(config,True)
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(MODULE_ROOT))
            tests=repo/'tests/data'
            unit=subprocess.run([sys.executable,'-B',str(tests/'test_migration.py')],env=env)
            if unit.returncode:return unit.returncode
            integrity=subprocess.run([sys.executable,'-B',str(tests/'test_integrity_gate.py')],env=env)
            if integrity.returncode:return integrity.returncode
            for name in ['test_pipeline','test_review_contract','test_integration_edges']:
                completed=subprocess.run([sys.executable,'-B',str(tests/(name+'.py')),'--output-root',str(output/name)],env=env)
                if completed.returncode:return completed.returncode
                report=json.loads((output/name/'report.json').read_text(encoding='utf-8'))
                if report.get('status','PASS') not in {'PASS','SUCCESS'}:return 2
            geometry=subprocess.run([config['python_specialist'],'-B',str(tests/'test_geometry.py'),'--output-root',str(output/'test_geometry')],env=env)
            if geometry.returncode:return geometry.returncode
            quality=subprocess.run([config['python_specialist'],'-B',str(tests/'test_extraction_quality.py')],env=env)
            if quality.returncode:return quality.returncode
            print('PASS: complete unit/fixture integrity regression suite');return 0
        if args.source_pdf is None:raise ValueError('--source-pdf is required')
        source=args.source_pdf.resolve()
        if not source.is_file():raise ValueError('Source PDF does not exist')
        if output==source.parent or source.is_relative_to(output):raise ValueError('Source PDF must be outside the output directory')
        selected=args.pages or ([69,102] if args.command=='smoke' else None)
        if not selected:raise ValueError('--pages is required')
        if args.command=='smoke' and (len(selected)>2 or not set(selected)<={69,102}):raise ValueError('Smoke is limited to Development pages 69 and 102')
        validate(config,True)
        if output.exists() and any(output.iterdir()) and not args.resume:raise ValueError('Output already exists; use --resume for the identical run or choose a new directory')
        if args.resume and not (output/'run_identity.json').is_file():raise ValueError('No resumable run_identity.json at the requested output')
        output.mkdir(parents=True,exist_ok=True)
        resolved=output/'runtime_config.json'
        if resolved.exists():
            if json.loads(resolved.read_text(encoding='utf-8'))!=config:raise ValueError('Resolved configuration changed; choose a fresh output directory')
        else:
            with resolved.open('x',encoding='utf-8') as stream:json.dump(config,stream,ensure_ascii=False,indent=2)
        from ocr_pipeline.runner import execute
        print('Processing',len(selected),'pages sequentially:',selected,flush=True)
        result=execute(source,selected,output,resolved)
        records=result['model_resource_records']
        print(json.dumps({'complete':result['all_required_outputs_present'],'pages':result['processed_page_count'],'resumed':result['resumed_pages'],
          'seconds':result['seconds'],'sampled_model_peak_RSS_MiB':max((r['observed_RSS_MiB'] for r in records),default=None),
          'minimum_sampled_available_RAM_MiB':min((r['minimum_RAM_MiB'] for r in records),default=None)},indent=2))
        return 0 if result['all_required_outputs_present'] else 2
    except (Exception,KeyboardInterrupt) as error:
        print(type(error).__name__+': '+str(error),file=sys.stderr);return 130 if isinstance(error,KeyboardInterrupt) else 2

if __name__=='__main__':sys.exit(main())
