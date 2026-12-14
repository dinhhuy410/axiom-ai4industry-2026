"""Bounded local model calls with process resource sampling and restart isolation."""
import os,subprocess,time
from pathlib import Path
import psutil
from .storage import Store,read_json,sha,canonical

class ModelFailure(RuntimeError):pass

class ModelBackend:
    def __init__(self,root,config,config_path):
        self.store=Store(root);self.config=config;self.config_path=str(config_path);self.process=None;self.records=[];self.log=None
    def start(self):
        if self.process and self.process.poll() is None:return
        available=psutil.virtual_memory().available/2**20
        if available<self.config['start_model_RAM_MiB']:raise ModelFailure(f'Model RAM guard: {available:.1f} MiB available')
        number=0
        while self.store.path(f'runtime/worker-{number:03d}.log').exists():number+=1
        self.log=self.store.path(f'runtime/worker-{number:03d}.log').open('x',encoding='utf-8')
        cache=self.store.path('runtime_cache');cache.mkdir(exist_ok=True)
        profile=self.store.path('runtime_profile');profile.mkdir(exist_ok=True)
        temporary=self.store.path('temporary');temporary.mkdir(exist_ok=True)
        env=os.environ.copy();env.update({'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','USERPROFILE':str(profile),'TEMP':str(temporary),'TMP':str(temporary),
          'PADDLE_HOME':str(cache/'paddle'),'PADDLE_PDX_CACHE_HOME':str(cache/'paddlex'),'PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK':'True',
          'HF_HOME':str(cache/'huggingface'),'MODELSCOPE_CACHE':str(cache/'modelscope'),'MPLCONFIGDIR':str(cache/'matplotlib'),
          'PADDLE_EXTENSION_DIR':str(cache/'extensions'),'XDG_CACHE_HOME':str(cache),'OMP_NUM_THREADS':str(self.config['threads']),'MKL_NUM_THREADS':str(self.config['threads'])})
        # The package is located beside its caller; no repository installation.
        package_root=str(Path(__file__).resolve().parent.parent);env['PYTHONPATH']=package_root
        self.process=subprocess.Popen([self.config['python_specialist'],'-B','-m','ocr_pipeline.native_worker','--root',str(self.store.root),'--config',self.config_path],
          stdin=subprocess.PIPE,stdout=self.log,stderr=subprocess.STDOUT,text=True,encoding='utf-8',env=env,cwd=package_root)
    def call(self,kind,image,tag=''):
        image=Path(image).resolve();image_sha=sha(image);identity=canonical([kind,image_sha,tag,self.config['models'],self.config['layout_threshold'],self.config.get('algorithm_sources')])[:24]
        base_identity=identity;retry=0
        while True:
            response=f'rpc/responses/{identity}.json';path=self.store.path(response)
            if path.exists():
                result=read_json(path)
                if result['status']=='SUCCESS':return result
            elif not self.store.path(f'rpc/requests/{identity}.json').exists():break
            retry+=1;identity=base_identity+f'-retry-{retry:03d}'
        self.start();request={'kind':kind,'image':str(image),'image_sha256':image_sha,'response':response,'native_directory':f'rpc/native/{identity}'}
        request_path=self.store.json(f'rpc/requests/{identity}.json',request)
        start=time.perf_counter();peak=0.;minimum=psutil.virtual_memory().available/2**20;samples=0
        self.process.stdin.write(str(request_path)+'\n');self.process.stdin.flush()
        failure=None
        while not path.exists():
            if self.process.poll() is not None:failure='Model worker exited before response';break
            try:
                parent=psutil.Process(self.process.pid);peak=max(peak,sum(p.memory_info().rss for p in [parent]+parent.children(recursive=True) if p.is_running())/2**20)
            except psutil.Error:pass
            minimum=min(minimum,psutil.virtual_memory().available/2**20);samples+=1
            if minimum<self.config['stop_RAM_MiB']:failure='Model process stopped at low RAM guard';break
            if time.perf_counter()-start>self.config['model_timeout_seconds']:failure='Model inference timeout';break
            time.sleep(self.config['sampling_seconds'])
        record={'kind':kind,'tag':tag,'wall_seconds':time.perf_counter()-start,'observed_RSS_MiB':peak,'minimum_RAM_MiB':minimum,'samples':samples,
          'sampling_seconds':self.config['sampling_seconds'],'failure':failure};self.records.append(record)
        self.store.json(f'rpc/resources/{identity}.json',record)
        if failure:
            self.close(kill=True);raise ModelFailure(failure)
        # Response file creation can become visible just before its final bytes.
        for attempt in range(100):
            try:result=read_json(path);break
            except ValueError:time.sleep(.02)
        else:raise ModelFailure('Incomplete model response')
        if result['status']!='SUCCESS':raise ModelFailure(result.get('error','Model inference failed'))
        if result['input_sha256']!=image_sha:raise ModelFailure('Model response provenance mismatch')
        return result
    def close(self,kill=False):
        if self.process and self.process.poll() is None:
            if kill:
                try:
                    for child in psutil.Process(self.process.pid).children(recursive=True):child.kill()
                except psutil.Error:pass
                self.process.kill()
            else:self.process.stdin.close()
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        if self.log:self.log.close()
        self.process=None
