"""Exercise the real geometry RPC dispatcher with model classes disabled."""
import sys,types,json,io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from ocr_pipeline.storage import sha
from ocr_pipeline.native_worker import serve

def main(root,image):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);image=Path(image).resolve()
    config=root/'config.json';config.write_text(json.dumps({'access_policy':{}}),encoding='utf-8')
    request=root/'request.json';request.write_text(json.dumps({'kind':'table_regions','image':str(image),'image_sha256':sha(image),'response':'response.json'}),encoding='utf-8')
    sys.modules['paddleocr']=types.SimpleNamespace(**{name:object for name in ['LayoutDetection','TableStructureRecognition','FormulaRecognition','TextRecognition']})
    sys.stdin=io.StringIO(str(request)+'\n');serve(root,config)
if __name__=='__main__':main(*sys.argv[1:])
