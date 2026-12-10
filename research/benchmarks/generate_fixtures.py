"""Generate an offline, deterministic synthetic dataset without market content."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent / 'fixtures'
FONT = 'C:/Windows/Fonts/arial.ttf'

def main():
    records=[]
    specs=[]
    # Mission 17-B reference: exact generator and values used by ocr_diagnostic.py.
    specs += [('legacy',f'{i}.{(i*137)%10000:04d}',True,i-10) for i in range(10,30)]
    negatives=['','123456','12.O345','---','1.2','EUR/USD','10.','..12','abc','1,2,3']
    specs += [('legacy',s,False,20+i) for i,s in enumerate(negatives)]
    specs += [('development',f'{i}.{(i*7919)%100000:05d}',True,i) for i in range(10,30)]
    specs += [('final',f'{i}.{(i*6151)%100000:05d}',True,i) for i in range(100,170)]
    specs += [('final',negatives[i%len(negatives)],False,170+i) for i in range(30)]
    for index,(split,text,valid,variant) in enumerate(specs):
        path=ROOT/split/f'{index:03d}.png';path.parent.mkdir(parents=True,exist_ok=True)
        im=Image.new('RGB',(500,180),(25,25,25)); draw=ImageDraw.Draw(im)
        size=(20,26,32,38)[variant%4]; y=(10,55,95)[variant%3]
        if split=='legacy': bg=(245,245,245); fg=(0,0,0); x=45
        else:
            bg=((245,245,245),(220,220,220),(255,255,255))[variant%3]
            fg=((0,0,0),(30,30,30),(60,60,60))[variant%3]; x=35+(variant%5)*8
        draw.rectangle((20,y,400,y+55),fill=bg)
        draw.text((x,y+4),text,font=ImageFont.truetype(FONT,size),fill=fg)
        im.save(path)
        records.append({'file':str(path.relative_to(ROOT)),'split':split,'expected':text if valid else None,'input_text':text,'valid':valid,'font':'Arial','size':size})
    (ROOT/'labels.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Fixtures:',len(records))
if __name__=='__main__': main()
