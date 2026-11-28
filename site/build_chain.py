"""Build site/landing/chain.js: the 'Find who did it' responsibility chain for every detected clearing.

Inputs (cached, regenerate with cache/chain/lookup_plots.py and cache/chain/s1_windows.py):
  cache/chain/plots_raw.json  point-in-polygon lookups at each clearing centroid, queried 2026-11-28:
      - Registrų centras open cadastre: geoportal.lt RC_sklypai_opendata/MapServer/0 (cadastral number)
      - state-land layer: maps.planuojustatau.lt Hosted/Valstybiniai_ir_NŽT_išnomuoti_sklypai (ntk_valsty = 'Y',
        registered right holder LIETUVOS RESPUBLIKA, land-use code)
      - VMT forest administration: geoportal.lt vmt_valst_reiksmes_miskai layers 1 (VMU regional unit), 2 (forestry)
      - forest cadastre: geoportal.lt vmt_mkd layer 1 (block / stand numbers)
  cache/chain/s1_windows.json Sentinel-1 RTC (Planetary Computer) VH backscatter, clearing vs 40-200 m forest ring,
      best split inside the Sentinel-2 window (same method as sentinel1.py). 'robust' = drop >= 1 dB overall,
      >= 1 dB right after the split and >= 1 dB at the end of the window; only robust windows are shown.
Permits and timber transport documents are NOT available as open machine-readable data, so those steps are
emitted as integrations, never as results. LT1 uses the repo's LT1 analysis and its synthetic example waybills.
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = json.loads((ROOT / 'cache/chain/plots_raw.json').read_text(encoding='utf-8'))
S1 = json.loads((ROOT / 'cache/chain/s1_windows.json').read_text(encoding='utf-8'))
src = (ROOT / 'site/landing/clearings.js').read_text(encoding='utf-8')
CL = json.loads(src[src.index('=') + 1:].rstrip().rstrip(';'))
DATA = json.loads((ROOT / 'site/data.json').read_text(encoding='utf-8'))

EN = {'Kazlų Rūdos': 'Kazlų Rūda', 'Varėnos': 'Varėna', 'Bagotosios': 'Bagotoji', 'Jūrės': 'Jūrė', 'Marcinkonių': 'Marcinkonys'}
USE = {'307': 'forest', '305': 'recreational forest', '322': 'defence'}
YIELD = (200, 350)  # m3/ha, VMT National Forest Inventory 2024 (pine 352, spruce 263, mean 271)


def uniq_fmt(u):
    return f'{u[:4]}-{u[4:8]}-{u[8:]}' if u and len(u) == 12 else u


out = {}
for reg in CL['regions']:
    for c in reg['clearings']:
        r = RAW[c['id']]
        cad = [x for x in r.get('cad', []) if isinstance(x, dict) and x.get('kadastro_nr')]
        st = [x for x in r.get('state', []) if isinstance(x, dict) and x.get('state') == 'Y']
        unit = [x.get('murp_pav') for x in r.get('unit', []) if isinstance(x, dict)]
        gir = [x.get('pavadinimas') for x in r.get('gir', []) if isinstance(x, dict)]
        mkd = [x for x in r.get('mkd', []) if isinstance(x, dict)]
        use = None
        if st:
            m = re.search(r'"reiksme": "(\d+)"', st[0].get('use') or '')
            use = USE.get(m.group(1)) if m else None
        rec = {
            'plot': cad[0]['kadastro_nr'] if cad else None,
            'uniq': None if cad else (uniq_fmt(st[0]['ntr']) if st else None),
            'owner': 'state' if st else ('private' if cad else None),
            'use': use,
            'unit': EN.get(unit[0], unit[0]) if unit else None,
            'forestry': EN.get(gir[0], gir[0]) if gir else None,
            'block': mkd[0]['kv_nr'] if mkd else None,
            'stand': mkd[0]['skl_nr'] if mkd else None,
            's2': reg['dates'],
            'est': [round(c['ha'] * YIELD[0]), round(c['ha'] * YIELD[1])],
        }
        w = S1.get(c['id'], {})
        if w.get('robust'):
            rec['s1'] = [w['before'], w['after'], w['drop']]
        if c.get('lt1'):
            lt1 = next(p for p in DATA['plots'] if p['id'] == 'LT1')
            wb = [x for x in DATA['waybills'] if x['plot'] == 'LT1']
            radar = DATA['lt1']['radar']
            rec['lt1'] = {
                'ha': lt1['cut_ha'],
                's2': [lt1['last_intact'], lt1['cut_seen']],
                's1': [radar['last_radar_before'], radar['first_radar_after'], radar['vh_drop_db']],
                'est': [lt1['cap_min_m3'], lt1['cap_max_m3']],
                'claimed': round(sum(x['m3'] for x in wb), 1),
                'loads': len(wb),
                'trucks': len({x['truck'] for x in wb}),
                'buyers': sorted({x['buyer'].replace(' (synthetic)', '') for x in wb}),
            }
        out[c['id']] = rec

js = 'window.CHAIN=' + json.dumps({'yield': YIELD, 'clearings': out}, ensure_ascii=False, separators=(',', ':')) + ';\n'
(ROOT / 'site/landing/chain.js').write_text(js, encoding='utf-8')
print(len(out), 'clearings ->', ROOT / 'site/landing/chain.js', len(js), 'bytes')
for k in ('kruuda-1', 'kruuda-2', 'kruuda-3', 'kruuda-7', 'dainava-1'):
    print(k, json.dumps(out[k], ensure_ascii=False))
