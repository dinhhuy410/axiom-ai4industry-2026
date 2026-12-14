"""Fresh Tesseract output with bounded CPU execution and source-native word boxes."""
import csv,os,subprocess,time
from pathlib import Path
import psutil
from .storage import Store,read_json,sha

def run_ocr(image,directory,config,family='best',psm=None,language=None,scale=(1,1),offset=(0,0),dpi=None):
    store=Store(directory);cache=store.root/'result.json'
    if cache.exists():return read_json(cache)
    available=psutil.virtual_memory().available/2**20
    if available<config['start_ocr_RAM_MiB']:raise RuntimeError('Insufficient available RAM for OCR')
    prefix=store.path('raw');tessdata=config['tessdata_best' if family=='best' else 'tessdata_fast'];psm=config['psm'] if psm is None else psm
    command=[config['engine'],str(image),str(prefix),'--tessdata-dir',tessdata,'-l',language or config['language'],
      '--oem',str(config['oem']),'--psm',str(psm),'--dpi',str(dpi or config['dpi']),'-c','tessedit_create_txt=1','-c','tessedit_create_tsv=1']
    env=os.environ.copy();env['OMP_THREAD_LIMIT']=str(config['threads']);start=time.perf_counter();peak=0.;minimum=available;samples=0;reason=None
    with store.path('stderr.log').open('xb') as log:
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log,env=env)
        while process.poll() is None:
            try:peak=max(peak,psutil.Process().memory_info().rss/2**20+psutil.Process(process.pid).memory_info().rss/2**20)
            except psutil.Error:pass
            minimum=min(minimum,psutil.virtual_memory().available/2**20);samples+=1
            if minimum<config['stop_RAM_MiB'] or time.perf_counter()-start>config['ocr_timeout_seconds']:
                reason='low_memory' if minimum<config['stop_RAM_MiB'] else 'timeout';process.kill();break
            time.sleep(config['sampling_seconds'])
        process.wait()
        if process.stdout:process.stdout.close()
    words=[]
    if process.returncode==0:
        with prefix.with_suffix('.tsv').open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream,delimiter='\t',quoting=csv.QUOTE_NONE):
                if row.get('level')!='5' or not row.get('text','').strip():continue
                x,y,w,h=[int(row[k]) for k in ['left','top','width','height']]
                words.append({'text':row['text'],'bbox':[x*scale[0]+offset[0],y*scale[1]+offset[1],(x+w)*scale[0]+offset[0],(y+h)*scale[1]+offset[1]],
                  'confidence':float(row['conf']),'line':[int(row[k]) for k in ['block_num','par_num','line_num']],'native_index':len(words)})
    result={'status':'FAILED' if process.returncode or reason else 'EMPTY' if not words else 'SUCCESS','words':words,
      'raw_text':prefix.with_suffix('.txt').read_text(encoding='utf-8') if prefix.with_suffix('.txt').exists() else '',
      'family':family,'language':language or config['language'],'oem':config['oem'],'psm':psm,'image_sha256':sha(image),
      'coordinate_transform':{'scale_to_source':list(scale),'offset_in_source':list(offset)},'command':command,
      'seconds':time.perf_counter()-start,'observed_process_tree_RSS_MiB':peak,'minimum_available_RAM_MiB':minimum,
      'samples':samples,'sampling_seconds':config['sampling_seconds'],'exit_code':process.returncode,'error':reason,'confidence_is_accuracy':False}
    store.json('result.json',result);return result
