"""Run Tesseract on existing fixture images; parameters fixed per invocation."""
import argparse,csv,io,json,re,statistics,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
NUMBER=re.compile(r'^\d{1,8}[.,]\d{2,8}$')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--exe',required=True)
    parser.add_argument('--split',choices=('development','final'),required=True)
    parser.add_argument('--psm',type=int,choices=(6,7,11,13),default=7)
    parser.add_argument('--min-confidence',type=float,default=85.0)
    args=parser.parse_args()
    started=time.perf_counter()
    version=subprocess.run([args.exe,'--version'],capture_output=True,text=True,check=True).stdout.splitlines()[0]
    startup_ms=1000*(time.perf_counter()-started)
    records=[r for r in json.loads((ROOT/'fixtures'/'labels.json').read_text(encoding='utf-8')) if r['split']==args.split]
    cases=[]
    for r in records:
        started=time.perf_counter()
        command=[args.exe,str(ROOT/'fixtures'/r['file']),'stdout','--psm',str(args.psm),'-l','eng','tsv']
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        elapsed=1000*(time.perf_counter()-started)
        if result.returncode:
            raise RuntimeError('Tesseract failed: '+result.stderr[:500])
        words=[x for x in csv.DictReader(io.StringIO(result.stdout),delimiter='\t') if x.get('text','').strip()]
        text=words[0]['text'].strip() if len(words)==1 else None
        confidence=float(words[0]['conf']) if len(words)==1 else None
        accepted=bool(text and NUMBER.fullmatch(text) and confidence>=args.min_confidence)
        cases.append({'file':r['file'],'expected':r['expected'],'valid':r['valid'],'text':text,'confidence':confidence,'accepted':accepted,'elapsed_ms':round(elapsed,1),'words':len(words)})
    valid=[c for c in cases if c['valid']]; negative=[c for c in cases if not c['valid']]
    times=sorted(c['elapsed_ms'] for c in cases)
    summary={'engine':version,'split':args.split,'configuration':{'psm':args.psm,'language':'eng','min_confidence':args.min_confidence,'whitelist':None,'note':'No whitelist: preserve invalid characters for rejection.'},'initialization_process_ms':round(startup_ms,1),'memory':'not measured','valid':len(valid),'negative':len(negative),'exact':sum(c['accepted'] and c['text']==c['expected'] for c in valid),'incorrect_accepted':sum(c['accepted'] and c['text']!=c['expected'] for c in valid),'rejected_valid':sum(not c['accepted'] for c in valid),'negative_accepted':sum(c['accepted'] for c in negative),'median_ms':statistics.median(times),'p95_nearest_rank_ms':times[(95*len(times)+99)//100-1]}
    out=ROOT/('tesseract_'+args.split+'.json')
    if out.exists(): raise FileExistsError('Preserve previous benchmark: '+str(out))
    out.write_text(json.dumps({'summary':summary,'cases':cases},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
