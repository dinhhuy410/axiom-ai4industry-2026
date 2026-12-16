"""CPU model service with explicit local weights and one cached session."""
import argparse,contextlib,gc,json,sys,time,traceback
from pathlib import Path
from .storage import Store,read_json,sha,install_guard

def plain(value):
    if isinstance(value,dict):return {str(k):plain(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [plain(v) for v in value]
    if hasattr(value,'tolist'):return plain(value.tolist())
    if hasattr(value,'item'):return value.item()
    if isinstance(value,Path):return str(value)
    return value

def serve(root,config_path):
    config=read_json(config_path);store=Store(root);install_guard(root,config['access_policy']);cached=None;kind_loaded=None
    started=time.perf_counter()
    with contextlib.redirect_stdout(sys.stderr):
        from paddleocr import LayoutDetection,TableStructureRecognition,FormulaRecognition,TextRecognition
    imports=time.perf_counter()-started
    classes={'layout':(LayoutDetection,'PP-DocLayout-S'),'table':(TableStructureRecognition,'SLANet_plus'),
      'formula':(FormulaRecognition,'PP-FormulaNet-S'),'recognition':(TextRecognition,'latin_PP-OCRv5_mobile_rec')}
    for line in sys.stdin:
        if not line.strip():continue
        request=read_json(line.strip());response=request['response'];start=time.perf_counter()
        try:
            if sha(request['image'])!=request['image_sha256']:raise ValueError('Model input source hash changed')
            kind=request['kind']
            if kind=='table_regions':
                from .table_geometry import detect_table_regions
                payload={'regions':detect_table_regions(request['image'])}
                store.json(response,{'status':'SUCCESS','kind':kind,'input_sha256':request['image_sha256'],'payload':payload,
                  'import_seconds':imports,'initialization_seconds':0.,'inference_seconds':0.,'wall_seconds':time.perf_counter()-start})
                continue
            cls,name=classes[kind];initialization=0.
            with contextlib.redirect_stdout(sys.stderr):
                if kind_loaded!=kind:
                    cached=None;gc.collect();before=time.perf_counter()
                    params={'model_name':name,'model_dir':config['models'][name]['directory'],'device':'cpu',
                      'cpu_threads':config['threads'],'enable_mkldnn':False}
                    if kind=='layout':params['layout_nms']=config['layout_nms']
                    cached=cls(**params);kind_loaded=kind;initialization=time.perf_counter()-before
                before=time.perf_counter();kwargs={'batch_size':1}
                if kind=='layout':kwargs['threshold']=config['layout_threshold']
                predictions=list(cached.predict(request['image'],**kwargs));inference=time.perf_counter()-before
                if not predictions:raise RuntimeError('Model yielded no output record')
                pred=predictions[0];native_directory=store.path(request['native_directory']);native_directory.mkdir(exist_ok=True)
                pred.save_to_json(str(native_directory))
            if kind=='layout':payload={'boxes':plain(pred['boxes'])}
            elif kind=='table':
                payload={'structure':plain(pred['structure']),'bbox':plain(pred['bbox'])}
                from .tables import measure_native_grid
                payload['measured_geometry']=measure_native_grid(request['image'],payload)
            elif kind=='formula':payload={'rec_formula':str(pred['rec_formula'])}
            else:payload={'rec_text':str(pred['rec_text']),'rec_score':float(pred['rec_score'])}
            result={'status':'SUCCESS','kind':kind,'input_sha256':request['image_sha256'],'payload':payload,
              'import_seconds':imports,'initialization_seconds':initialization,'inference_seconds':inference,'wall_seconds':time.perf_counter()-start}
        except Exception as error:
            result={'status':'FAILED','kind':request['kind'],'input_sha256':request['image_sha256'],'error':type(error).__name__+': '+str(error),
              'wall_seconds':time.perf_counter()-start,'traceback':traceback.format_exc(limit=5)}
        store.json(response,result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--config',required=True);a=p.parse_args();serve(a.root,a.config)
