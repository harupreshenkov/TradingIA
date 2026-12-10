"""Run the existing RapidOCR pipeline against a frozen fixture split."""
import argparse,json,statistics,time,sys
from pathlib import Path
from PIL import Image
from rapidocr_onnxruntime import RapidOCR
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from src.price_ocr import read_dynamic
ROOT=Path(__file__).resolve().parent

def main():
 p=argparse.ArgumentParser();p.add_argument('--split',choices=('legacy','development','final'),default='final');args=p.parse_args()
 records=[r for r in json.loads((ROOT/'fixtures'/'labels.json').read_text(encoding='utf-8')) if r['split']==args.split]
 t=time.perf_counter();engine=RapidOCR();init=(time.perf_counter()-t)*1000; results=[]
 for record in records:
  image=Image.open(ROOT/'fixtures'/record['file']).convert('RGB');t=time.perf_counter()
  out=read_dynamic(image,engine); ms=(time.perf_counter()-t)*1000
  results.append({'file':record['file'],'expected':record['expected'],'valid':record['valid'],'state':out['state'],'observed':out.get('text'),'confidence':out.get('confidence'),'latency_ms':round(ms,1)})
  if len(results)%10==0:print('processed',len(results),'/',len(records),flush=True)
 times=sorted(x['latency_ms'] for x in results); valid=[x for x in results if x['valid']]; neg=[x for x in results if not x['valid']]
 accepted=lambda x:x['state']=='observado_no_verificado'
 summary={'engine':'RapidOCR 1.2.3','split':args.split,'initialization_ms':round(init,1),'valid':len(valid),'negative':len(neg),'exact':sum(accepted(x) and x['observed']==x['expected'] for x in valid),'incorrect_accepted':sum(accepted(x) and x['observed']!=x['expected'] for x in valid),'negative_accepted':sum(accepted(x) for x in neg),'rejected_valid':sum(not accepted(x) for x in valid),'median_ms':statistics.median(times),'p95_ms':times[int(.95*(len(times)-1))],'memory':'no medido'}
 (ROOT/f'rapidocr_{args.split}.json').write_text(json.dumps({'summary':summary,'cases':results},ensure_ascii=False,indent=2),encoding='utf-8');print(summary,flush=True)
if __name__=='__main__':main()
