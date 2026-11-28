import json,sys,numpy as np,pandas as pd
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/workspace/loadproof_repo')
from sentinel1 import find_split, MIN_DROP_DB
import planetary_computer as pc
from pystac_client import Client
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from shapely.geometry import Polygon, mapping, box
from shapely.ops import transform
from pyproj import Transformer
s=open('/workspace/loadproof_repo/site/landing/clearings.js').read()
d=json.loads(s[s.index('=')+1:].rstrip().rstrip(';'))
client=Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",modifier=pc.sign_inplace)
res={}
for r in d['regions']:
    lo,hi=date.fromisoformat(r['dates'][0]),date.fromisoformat(r['dates'][1])
    w,s_,e,n=r['bbox']
    items=list(client.search(collections=["sentinel-1-rtc"],intersects=mapping(box(w,s_,e,n)),datetime=f"{lo-timedelta(days=30)}/{hi+timedelta(days=30)}").items())
    # keep items covering whole bbox
    items=[it for it in items if Polygon(it.geometry['coordinates'][0]).contains(box(w,s_,e,n))] if all(it.geometry['type']=='Polygon' for it in items) else items
    print(r['id'],len(items),'scenes',flush=True)
    polys={c['id']:Polygon(c['ll']) for c in r['clearings']}
    def read(it):
        out={'date':it.datetime.date(),'time':it.datetime.isoformat()}
        try:
            for pol in ('vh',):
                with rasterio.open(it.assets[pol].href) as src:
                    tr=Transformer.from_crs(4326,src.crs,always_xy=True)
                    P={k:transform(tr.transform,g) for k,g in polys.items()}
                    allb=box(*transform(tr.transform,box(w,s_,e,n)).bounds).buffer(300)
                    win=from_bounds(*allb.bounds,transform=src.transform).round_offsets().round_lengths()
                    a=src.read(1,window=win,boundless=True,fill_value=src.nodata if src.nodata is not None else 0)
                    t=src.window_transform(win)
                valid=np.isfinite(a)&(a>0)
                if src.nodata is not None: valid&=(a!=src.nodata)
                for k,g in P.items():
                    ring=g.buffer(200).difference(g.buffer(40))
                    mp=geometry_mask([mapping(g)],a.shape,t,invert=True)&valid
                    mr=geometry_mask([mapping(ring)],a.shape,t,invert=True)&valid
                    if mp.sum()<15 or mr.sum()<50: continue
                    out[k]=10*np.log10(a[mp].mean())-10*np.log10(a[mr].mean())
        except Exception as ex:
            print('!',it.id,ex,flush=True); return None
        return out
    with ThreadPoolExecutor(8) as ex: rows=[x for x in ex.map(read,items) if x]
    df=pd.DataFrame(rows).sort_values('time').reset_index(drop=True)
    df.to_csv(f's1_{r["id"]}.csv',index=False)
    for k in polys:
        if k not in df: continue
        sub=df[['date',k]].dropna().rename(columns={k:'vh_diff'}).reset_index(drop=True)
        b=find_split(sub,lo,hi)
        rec={'n':len(sub)}
        if b:
            drop,i=b; rec.update(drop=round(float(drop),2),before=str(sub['date'].iloc[i-1]),after=str(sub['date'].iloc[i]),confirmed=bool(drop>=MIN_DROP_DB))
        res[k]=rec; print(k,rec,flush=True)
json.dump(res,open('s1_windows.json','w'),indent=1)
