import json,sys,requests,time
sys.path.insert(0,'/workspace/forest_os_video/src')
from cad import cad
from own import state, L
from q import q
s=open('/workspace/loadproof_repo/site/landing/clearings.js').read()
d=json.loads(s[s.index('=')+1:].rstrip().rstrip(';'))
out={}
for r in d['regions']:
  for c in r['clearings']:
    lo,la=c['lon'],c['lat']
    rec={}
    for k,f in [('cad',lambda:cad(lo,la)),('state',lambda:state(lo,la)),('unit',lambda:L(1,lo,la)),('gir',lambda:L(2,lo,la)),('grp',lambda:L(6,lo,la)),('mkd',lambda:[x['attributes'] for x in q(lo,la).get('features',[])])]:
      for t in range(3):
        try: rec[k]=f(); break
        except Exception as e: rec[k]={'err':str(e)}; time.sleep(2)
    out[c['id']]=rec
    print(c['id'], json.dumps(rec,ensure_ascii=False,default=str)[:400], flush=True)
json.dump(out,open('plots_raw.json','w'),ensure_ascii=False,default=str,indent=1)
