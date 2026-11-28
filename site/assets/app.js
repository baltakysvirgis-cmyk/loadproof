/* Forest OS — static front-end prototype. All numbers come from data.js (exported by site/build_data.py). */
(() => {
const D = window.LP_DATA;
const P = Object.fromEntries(D.plots.map(p => [p.id, p]));
const LT1 = P.LT1;
// Python-style rounding (half to even) so the site shows exactly what the Python app shows (990.5 -> 990)
const rhe = (n, d) => { const f = 10 ** d, x = n * f, r = Math.round(x); return (Math.abs(x % 1) === 0.5 ? (r % 2 === 0 ? r : r - 1) : r) / f; };
const fmt = (n, d = 0) => rhe(Number(n), d).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const sgn = n => (n < 0 ? '−' : '+') + fmt(Math.abs(n));
const dshort = s => { const d = new Date(s + 'T12:00:00'); return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };
const $ = s => document.querySelector(s);
const sentence = s => { s = String(s || '').toLowerCase().replace(/\bosinfor\b/g, 'OSINFOR').replace(/\beu\b/g, 'EU'); return s.charAt(0).toUpperCase() + s.slice(1); };
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// ------------------------------------------------------------------ modules
const MODULES = [
  { id: 'overview', name: 'Overview', icon: 'M3 12l9-8 9 8M5 10v10h14V10' },
  { label: 'Forest lifecycle' },
  { id: 'plan', step: 1, name: 'Plan & health', icon: 'M12 3v18M5 10l7-7 7 7' },
  { id: 'harvest', step: 2, name: 'Harvest', icon: 'M3 21h18M6 21V10l6-5 6 5v11' },
  { id: 'transport', step: 3, name: 'Transport & supply', sub: 'LoadProof', icon: 'M3 7h11v9H3zM14 10h4l3 3v3h-7' },
  { id: 'market', step: 4, name: 'Market & compliance', icon: 'M4 19V9m5 10V5m5 14v-7m5 7V3' },
  { id: 'replant', step: 5, name: 'Replanting', icon: 'M12 21v-8m0 0c0-4 3-7 7-7 0 4-3 7-7 7zm0 0c0-3-2-6-6-6 0 3 2 6 6 6z' },
  { label: 'Public sector' },
  { id: 'authority', name: 'Authority view', sub: 'B2G', icon: 'M3 10l9-6 9 6M5 10v8m4-8v8m6-8v8m4-8v8M3 20h18' },
  { label: '' },
  { id: 'settings', name: 'Settings', icon: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 00-2-1.2L14 3h-4l-.5 2.6a7 7 0 00-2 1.2l-2.4-1-2 3.4 2 1.6a7 7 0 000 2.4l-2 1.6 2 3.4 2.4-1a7 7 0 002 1.2L10 21h4l.5-2.6a7 7 0 002-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2z' },
];
const MOD = Object.fromEntries(MODULES.filter(m => m.id).map(m => [m.id, m]));

// ------------------------------------------------------------------ alerts (built from data)
const today = D.lt1.harvest?.days.find(d => d.today);
const ndviLast = D.lt1.ndvi[D.lt1.ndvi.length - 1];
const ndviBefore = D.lt1.ndvi.filter(x => x.date < LT1.last_intact);
const ndviPre = ndviBefore.length ? (a => a[Math.floor(a.length / 2)])(ndviBefore.slice(-6).map(x => x.ndvi).sort()) : null; // median of the last 6 clear pre-cut scenes
const lt1Waybills = D.waybills.filter(w => w.plot === 'LT1');
const lastLT1 = lt1Waybills.map(w => w.date).sort().pop();
const peru = Object.fromEntries(D.peru.map(c => [c.id, c]));
const dup = (() => { const seen = {}; for (const w of D.waybills) { const k = w.truck + w.date + w.m3; if (seen[k]) return [seen[k], w]; seen[k] = w; } return null; })();
const W1001 = D.waybills.find(w => w.waybill === 'W-1001');
const peruTotal = id => fmt(peru[id].moved_without_authorisation_m3.total, 0);

const A = [];
const add = a => A.push({ sources: [], demo: false, synthetic: false, top: false, ...a });
// top = shown on the Overview feed (the 8 strongest). Other alerts only appear on their module page.
add({ id: 'lt1-overdraft', top: true, sev: 'critical', module: 'transport', plot: 'LT1', kind: 'lt1', time: lastLT1,
  title: `Overdraft: LT1 Kazlų Rūda, ${sgn(LT1.balance_m3)} m³`,
  sub: `Waybills claim ${fmt(LT1.claimed_m3)} m³. The satellite says at most ${fmt(LT1.deposit_m3)}.`, sources: ['Sentinel-2', 'Sentinel-1', 'Waybill'] });
add({ id: 'W-1001', top: true, sev: 'critical', module: 'transport', plot: 'LT1', kind: 'lt1', waybill: 'W-1001', time: W1001.date,
  title: 'Load before cut detected · W‑1001', sub: `Dated ${dshort(W1001.date)}, but the forest was still standing in November.`, sources: ['Sentinel-2', 'Waybill'] });
if (dup) add({ id: 'dup', top: true, sev: 'critical', module: 'transport', plot: dup[1].plot, kind: 'lt1', waybill: dup[1].waybill, time: dup[1].date,
  title: `Waybill reused: ${dup[1].waybill.replace('-', '‑')} copies ${dup[0].waybill.replace('-', '‑')}`, sub: 'Same truck, same day, same volume, presented twice.', sources: ['Waybill'] });
const hs = today ? today.status : 'YELLOW';
add({ id: 'harvest-lt1', top: true, sev: hs === 'GREEN' ? 'ok' : hs === 'RED' ? 'critical' : 'warning', module: 'harvest', plot: 'LT1', kind: 'harvest', time: today?.date,
  title: hs === 'GREEN' ? 'Harvest window open: ground is firm' : 'Harvest window: ground not frozen, soil-damage risk',
  sub: D.lt1.harvest?.recommendation || '', sources: ['Open-Meteo', 'Sentinel-1'] });
add({ id: 'fire-demo', top: true, sev: 'warning', module: 'plan', kind: 'fire', time: D.generated, demo: true,
  title: 'Fire risk high: Plot B (thermal + IoT)', sub: 'Example alert type. No live fire sensors yet.', sources: ['Landsat thermal', 'Kinéis IoT', 'Weather'] });
add({ id: 'regrowth-lt1', top: true, sev: 'info', module: 'replant', plot: 'LT1', kind: 'regrowth', time: ndviLast.date,
  title: 'Regrowth watch: LT1 canopy not back yet', sub: `Greenness (NDVI) is ${ndviLast.ndvi.toFixed(2)}, was ${ndviPre ? ndviPre.toFixed(2) : '–'} before the cut.`, sources: ['Sentinel-2'] });
add({ id: 'beetle-lt1', top: true, sev: D.lt1.beetle?.flag === 'GREEN' ? 'ok' : 'warning', module: 'plan', plot: 'LT1', kind: 'beetle', time: D.lt1.beetle?.last,
  title: 'Forest health: no beetle stress around LT1', sub: 'Bark-beetle watch is green.', sources: ['Sentinel-2'] });
add({ id: 'vq', top: true, sev: 'critical', module: 'authority', kind: 'peru', caseId: 'peru-vq-arco-iris', time: '2017-08-01',
  title: 'Papers say harvested, satellite shows no logging', sub: `Peru, official red list: ${peruTotal('peru-vq-arco-iris')} m³ moved without authorisation.`, sources: ['Landsat 8', 'Sentinel-2', 'OSINFOR'] });
add({ id: 'ata', sev: 'critical', module: 'authority', kind: 'peru', caseId: 'peru-atahualpa', time: '2018-11-13',
  title: 'Papers say harvested, satellite shows no logging', sub: `Peru, permit revoked: ${peruTotal('peru-atahualpa')} m³ moved without authorisation.`, sources: ['Sentinel-2', 'OSINFOR'] });
add({ id: 'control', sev: 'ok', module: 'authority', kind: 'peru', caseId: 'peru-control-logged', time: '2024-09-01',
  title: 'Satellite confirms logging (control case)', sub: 'Official green list: the permitted harvest is visible from space.', sources: ['Sentinel-2', 'OSINFOR'] });
add({ id: 'eudr', sev: 'info', module: 'market', plot: 'LT1', kind: 'lt1', time: D.generated,
  title: 'EUDR evidence bundle ready for LT1', sub: 'Polygon, harvest dates and evidence chain in one file (demo format).', sources: ['EUDR'] });

const SEV_ORDER = { critical: 0, warning: 1, info: 2, ok: 3 };
const SEV_COLOR = { critical: '#ef4444', warning: '#f59e0b', info: '#38bdf8', ok: '#22c55e' };
const SEV_LABEL = { critical: 'Critical', warning: 'Warning', info: 'Info', ok: 'OK' };

const QUEUED = new Set(['dup', 'W-1001']); // arrive one by one on the live feed (replay)
let arrived = A.filter(a => !QUEUED.has(a.id)).map(a => a.id);
const queue = A.filter(a => QUEUED.has(a.id)).map(a => a.id).reverse();
let fresh = new Set();
let filter = { sev: 'all', q: '' };
let current = { view: 'overview', alert: null };

// ------------------------------------------------------------------ nav
function navHTML() {
  return MODULES.map(m => {
    if (m.label !== undefined) return m.label ? `<div class="nav-label">${m.label}</div>` : '<div class="h-3"></div>';
    const n = A.filter(a => a.module === m.id && a.sev === 'critical' && arrived.includes(a.id)).length;
    const lead = m.step ? `<span class="step">${m.step}</span>` : `<svg class="w-[18px] h-[18px]" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${m.icon}"/></svg>`;
    return `<a class="nav-item ${current.view === m.id ? 'active' : ''}" href="#${m.id}">${lead}<span>${m.name}${m.sub ? ` <span class="text-[11px] text-slate-500 font-normal">· ${m.sub}</span>` : ''}</span>${n ? `<span class="count">${n}</span>` : ''}</a>`;
  }).join('');
}
function renderNav() { $('#nav').innerHTML = navHTML(); $('#mnavInner').innerHTML = `<div class="flex items-center gap-2 px-3 h-12 font-bold text-white">Forest OS</div>` + navHTML(); }

// ------------------------------------------------------------------ pieces
const sevChip = s => `<span class="sev ${s}"><span class="dot"></span>${SEV_LABEL[s]}</span>`;
const slider = (before, after, lb, la, cls = 'sq') => `<div class="ba ${cls}" style="--x:50%"><img src="${before}" alt="${lb}"><img class="after" src="${after}" alt="${la}"><div class="handle"></div>
  <span class="lbl" style="left:10px">${lb}</span><span class="lbl" style="right:10px">${la}</span><input type="range" min="0" max="100" value="50" aria-label="Before / after"></div>`;
const fact = (v, l, cls = '') => `<div class="card px-4 py-3.5"><div class="text-[28px] leading-none font-extrabold tracking-tight text-white ${cls}">${v}</div><div class="text-[13px] text-slate-400 mt-1.5">${l}</div></div>`;
const moreToggle = (inner, label = 'Show details') => `<button class="more-btn" data-more>${label} <span>▾</span></button><div class="more hidden">${inner}</div>`;

function alertCard(a) {
  const m = MOD[a.module];
  return `<div class="alert ${fresh.has(a.id) ? 'enter' : ''} ${current.alert === a.id ? 'selected' : ''}" style="--sev:${SEV_COLOR[a.sev]}" data-alert="${a.id}">
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2">${sevChip(a.sev)}<span class="text-[12px] text-slate-500 truncate">${m.name}</span>
        ${fresh.has(a.id) ? '<span class="tag" style="color:#86efac;border-color:rgba(74,222,128,.3)">NEW</span>' : ''}
        ${a.demo ? '<span class="tag demo">demo</span>' : ''}<span class="ml-auto text-[12px] text-slate-500 tabular-nums shrink-0">${a.time ? dshort(a.time) : ''}</span></div>
      <div class="mt-2 text-[16px] font-semibold text-white leading-snug">${esc(a.title)}</div>
      <div class="mt-1 text-[14px] text-slate-400 leading-snug">${esc(a.sub)}</div>
    </div>
    <svg class="w-4 h-4 text-slate-600 self-center shrink-0 hidden sm:block" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="m9 6 6 6-6 6"/></svg>
  </div>`;
}
function feedList(module) {
  const q = filter.q.toLowerCase();
  const idx = id => A.findIndex(a => a.id === id);
  return arrived.map(id => A.find(a => a.id === id)).filter(a =>
    (module ? a.module === module : a.top) && (module || filter.sev === 'all' || a.sev === filter.sev) &&
    (!q || (a.title + a.sub + (a.plot || '') + (a.waybill || '')).toLowerCase().includes(q)))
    .sort((x, y) => (fresh.has(y.id) - fresh.has(x.id)) || SEV_ORDER[x.sev] - SEV_ORDER[y.sev] || idx(x.id) - idx(y.id));
}
function feedHTML(module) {
  const list = feedList(module);
  const sevs = ['all', 'critical', 'warning', 'info', 'ok'];
  const pills = module ? '' : `<div class="flex items-center gap-1.5 flex-wrap mb-3">
      ${sevs.map(s => `<button class="px-3 py-1 rounded-lg text-[13px] font-medium border ${filter.sev === s ? 'bg-white/10 border-white/15 text-white' : 'border-transparent text-slate-400 hover:text-white'}" data-sev="${s}">${s === 'all' ? 'All' : SEV_LABEL[s]}</button>`).join('')}
      <span class="ml-auto text-[11.5px] text-slate-500 hidden sm:flex items-center gap-1.5"><span class="pulse"></span>live feed · replay of real findings</span></div>`;
  return `${pills}<div class="space-y-3" id="feed">${list.map(alertCard).join('') || '<div class="text-sm text-slate-500 p-6 text-center card">No alerts match.</div>'}</div>`;
}
function kpis() {
  const k = D.kpis;
  const items = [
    ['Loads checked', fmt(k.loads_checked), 'against satellite evidence'],
    ['Loads flagged', fmt(k.red_waybills), `${fmt(k.m3_flagged)} m³ of wood in question`, 'text-amber-300'],
    ['LT1 wallet', `${sgn(LT1.balance_m3)}<span class="text-sm sm:text-sm sm:text-xl text-slate-500 font-semibold"> m³</span>`, 'claimed minus what the forest could yield', 'text-red-400'],
  ];
  return `<div class="grid grid-cols-3 gap-2 sm:gap-3.5">${items.map(([l, v, s, c]) => `
    <div class="card px-3 sm:px-5 py-3 sm:py-4"><div class="text-[11.5px] sm:text-[11.5px] sm:text-[13px] text-slate-400 font-medium">${l}</div><div class="kpi-val mt-1 sm:mt-1.5 ${c || ''}">${v}</div><div class="hidden sm:block hidden sm:block text-[12.5px] text-slate-500 mt-1">${s}</div></div>`).join('')}</div>`;
}
const ONE = { plan: 'Spot stress and fire risk early', harvest: 'Cut on frozen, dry ground', transport: 'Check every load against the satellite', market: 'Proof of origin for EU buyers', replant: 'Prove the forest grows back' };
function ecosystem() {
  const steps = MODULES.filter(m => m.step);
  return `<div class="flex md:grid md:grid-cols-5 gap-3 overflow-x-auto -mx-1 px-1 pb-1 snap-x">${steps.map((m, i) => {
    const worst = A.filter(a => a.module === m.id && arrived.includes(a.id)).sort((x, y) => SEV_ORDER[x.sev] - SEV_ORDER[y.sev])[0];
    return `<a href="#${m.id}" class="eco-node card p-4 block relative overflow-hidden min-w-[170px] md:min-w-0 snap-start">
      <div class="absolute inset-x-0 top-0 h-0.5" style="background:${worst ? SEV_COLOR[worst.sev] : '#334155'}"></div>
      <div class="flex items-center justify-between"><span class="w-6 h-6 rounded-md grid place-items-center text-[11px] font-bold bg-white/5 text-slate-300">${m.step}</span>${i < steps.length - 1 ? '<span class="text-slate-600 hidden md:inline">→</span>' : ''}</div>
      <div class="mt-3 text-[15px] font-semibold text-white leading-tight">${m.name}${m.sub ? ` <span class="text-[11px] text-emerald-300/80 font-medium">${m.sub}</span>` : ''}</div>
      <div class="text-[13px] text-slate-400 mt-1 leading-snug">${ONE[m.id]}</div></a>`;
  }).join('')}</div>`;
}

// ------------------------------------------------------------------ maps
const maps = {};
function plotLayer(p) {
  const sev = { RED: '#ef4444', YELLOW: '#f59e0b', GREEN: '#22c55e' }[p.verdict];
  return L.polygon(p.geometry.coordinates[0].map(([x, y]) => [y, x]), { color: sev, weight: 2, fillOpacity: .25 }).bindTooltip(`<b>${esc(p.name)}</b><br>${p.verdict} · ${sgn(p.balance_m3)} m³${p.real_satellite ? '' : ' · synthetic'}`);
}
function mountMap(el, ids, opts = {}) {
  if (!window.L || !document.getElementById(el)) return;
  if (maps[el]) maps[el].remove();
  const m = L.map(el, { zoomControl: !opts.mini, scrollWheelZoom: !opts.mini });
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(m);
  const layers = ids.map(id => plotLayer(P[id]).addTo(m));
  if (opts.mini) ids.forEach(id => { const p = P[id], c = p.geometry.coordinates[0]; const lat = c.reduce((s, x) => s + x[1], 0) / c.length, lon = c.reduce((s, x) => s + x[0], 0) / c.length;
    const col = { RED: '#ef4444', YELLOW: '#f59e0b', GREEN: '#22c55e' }[p.verdict];
    L.marker([lat, lon], { icon: L.divIcon({ className: '', html: `<div class="pin" style="--c:${col}"><span>${p.id}</span></div>`, iconSize: [0, 0] }) }).addTo(m); });
  const g = L.featureGroup(layers), fit = () => { m.invalidateSize(); m.fitBounds(g.getBounds(), { padding: [opts.pad || 30, opts.pad || 30], maxZoom: opts.maxZoom || 16 }); };
  fit(); maps[el] = m; setTimeout(fit, 80);
}

// ------------------------------------------------------------------ views
const header = (title, sub, right = '') => `<div class="flex items-end justify-between gap-4 flex-wrap mb-6"><div>
  <h1 class="text-[26px] lg:text-[32px] font-bold tracking-tight text-white">${title}</h1><p class="text-[15px] text-slate-400 mt-1.5 max-w-xl">${sub}</p></div>${right}</div>`;
const wrap = inner => `<div class="max-w-[1280px] mx-auto px-5 lg:px-10 py-7 lg:py-9">${inner}
  <div class="text-center text-[11px] text-slate-600 mt-12 pb-4">Real Sentinel data · synthetic waybills · demo</div></div>`;
const secTitle = t => `<h2 class="text-[17px] font-semibold text-white mb-3.5">${t}</h2>`;
const greet = () => { const h = new Date().getHours(); return `Good ${h < 12 ? 'morning' : h < 18 ? 'afternoon' : 'evening'}, Pijus`; };

const VIEWS = {
  overview() {
    return wrap(header(greet(), 'One platform for the whole forest lifecycle. LoadProof checks every load against what satellites saw.') + kpis() +
      `<div class="mt-6">${ecosystem()}</div>
      <div class="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_400px] gap-6 mt-8">
        <section class="min-w-0">${secTitle('Alerts')}${feedHTML()}</section>
        <aside class="space-y-4">
          <div class="card p-4 cursor-pointer" data-alert="lt1-overdraft"><div class="text-[19px] font-bold text-white leading-snug">Paper says ${fmt(LT1.claimed_m3)} m³.<br>Space says ${fmt(LT1.deposit_m3)}.</div>
            <div class="mt-3">${slider(D.lt1.images.before, D.lt1.images.after, 'BEFORE', 'AFTER')}</div>
            <div class="text-[12.5px] text-slate-500 mt-2.5">LT1 Kazlų Rūda · ${LT1.cut_ha} ha cut · drag to compare</div></div>
          <div class="card p-3"><div id="miniMap" class="h-44 rounded-xl"></div></div>
        </aside></div>`);
  },
  plan() {
    const b = D.lt1.beetle;
    return wrap(header('<span class="text-slate-500">1 ·</span> Plan & health', 'Know each stand before you cut. Not optical images alone: five sources together.') +
      `<div class="grid md:grid-cols-3 gap-4">
        <div class="card p-5">${sevChip('ok')}<div class="text-[18px] font-semibold text-white mt-3">Bark-beetle watch</div><div class="text-[14px] text-slate-400 mt-1.5">No stress signal around LT1.</div><div class="mt-3"><span class="tag real">real · Sentinel-2</span></div></div>
        <div class="card p-5"><span class="tag demo">demo</span><div class="text-[18px] font-semibold text-white mt-3">Fire risk</div><div class="text-[14px] text-slate-400 mt-1.5">Thermal satellites plus Kinéis ground sensors. Weather stations as fallback.</div></div>
        <div class="card p-5"><span class="tag demo">demo</span><div class="text-[18px] font-semibold text-white mt-3">Stand age & carbon</div><div class="text-[14px] text-slate-400 mt-1.5">Mature stands sequester less carbon: harvest them responsibly, then replant.</div></div></div>
      <div class="card p-4 mt-4 flex flex-wrap gap-x-6 gap-y-2 items-center"><span class="section-title">Sensing stack</span>
        ${[['Optical', 1], ['Radar', 1], ['Thermal', 0], ['Satellite IoT', 1], ['Weather', 1]].map(([t, l]) => `<span class="text-[14px] ${l ? 'text-slate-200' : 'text-slate-500'}">${t}${l ? '' : ' <span class="tag demo">roadmap</span>'}</span>`).join('')}</div>
      <div class="mt-8">${secTitle('Alerts')}${feedHTML('plan')}</div>
      ${moreToggle(`<div class="card p-4 text-[13px] text-slate-400 leading-relaxed">${esc(b.message)} ${fmt(b.n_scenes)} Sentinel-2 dates, ${dshort(b.first)} to ${dshort(b.last)}. Thresholds are unvalidated and there is no spruce mask yet. Fire and stand-age layers are not connected in this prototype.</div>`)}`);
  },
  harvest() {
    const h = D.lt1.harvest;
    return wrap(header('<span class="text-slate-500">2 ·</span> Harvest', 'Cut when the ground is frozen or dry: less soil damage, fewer idle machine days.') +
      `<div class="card p-6"><div class="flex items-center justify-between"><div class="section-title">LT1 · next days</div><span class="tag real">real · Open-Meteo</span></div>
        <div class="text-white font-bold text-[22px] mt-2 leading-snug">${esc(h.recommendation)}</div>${harvestStrip(false)}
        <div class="flex gap-5 mt-4 text-[13px] text-slate-400"><span><i class="inline-block w-2.5 h-2.5 rounded-sm bg-green-500 mr-1.5"></i>firm</span><span><i class="inline-block w-2.5 h-2.5 rounded-sm bg-amber-500 mr-1.5"></i>marginal</span><span><i class="inline-block w-2.5 h-2.5 rounded-sm bg-red-500 mr-1.5"></i>soft, avoid</span></div></div>
      <div class="grid md:grid-cols-2 gap-4 mt-4">
        <div class="card p-5"><div class="text-[17px] font-semibold text-white">Permits</div><div class="text-[14px] text-slate-400 mt-1.5">Lithuanian felling permits are public (VMT). We compare them with what the satellite sees.</div><div class="mt-3"><span class="tag demo">integration planned</span></div></div>
        <div class="card p-5"><div class="text-[17px] font-semibold text-white">Least harm</div><div class="text-[14px] text-slate-400 mt-1.5">Frozen or dry ground carries the machines without ruts.</div></div></div>
      <div class="mt-8">${secTitle('Alerts')}${feedHTML('harvest')}</div>
      ${moreToggle(`<div class="card p-4 text-[13px] text-slate-400 leading-relaxed">Frozen soil or snow above 40 cm counts as good winter conditions (Harvester Seasons, FI). Thresholds like −1 °C for 2 days and soil moisture 0.30 / 0.40 are our assumptions. Today: ${esc(today.reason)}. Source: ${esc(h.source)}.</div>`)}`);
  },
  transport() {
    const rows = D.plots.map(p => `<tr><td class="font-medium text-white">${esc(p.name)}</td><td>${verdictPill(p.verdict)}</td><td class="tabular-nums text-right">${fmt(p.deposit_m3)}</td><td class="tabular-nums text-right">${fmt(p.withdrawn_m3)}</td>
      <td class="tabular-nums text-right font-semibold ${p.balance_m3 < 0 ? 'text-red-300' : 'text-emerald-300'}">${sgn(p.balance_m3)}</td></tr>`).join('');
    return wrap(header('<span class="text-slate-500">3 ·</span> Transport & supply <span class="tag real align-middle ml-2">LoadProof</span>', 'Every plot is a bank account funded by the satellite. Every waybill withdraws from it.') +
      evidenceBody(LT1, {}, true) +
      `<div class="mt-8">${secTitle('Alerts')}${feedHTML('transport')}</div>
      ${moreToggle(`<div class="card overflow-x-auto"><table class="tbl"><thead><tr><th>Plot</th><th>Verdict</th><th class="text-right">Deposit m³</th><th class="text-right">Claimed m³</th><th class="text-right">Balance m³</th></tr></thead><tbody>${rows}</tbody></table></div><div class="text-[12px] text-slate-500 mt-2">LT1 satellite data is real; all waybills and plots A–D are synthetic.</div>`, 'Show all plots')}`);
  },
  market() {
    return wrap(header('<span class="text-slate-500">4 ·</span> Market & compliance', 'Buyers get proof of origin per load and an EUDR-shaped evidence bundle. EUDR applies from 30 Dec 2026.') +
      `<div class="card p-6 max-w-xl"><div class="section-title">Evidence for LT1</div>
        <div class="mt-4 space-y-3">${[['Geolocation polygon', 1], ['Harvest dates from optical + radar', 1], ['Volume vs what the forest could yield', 1], ['Tamper-evident evidence chain', 1], ['Official TRACES submission', 0]].map(([t, ok]) => `<div class="flex items-center gap-3 text-[15px]"><span class="w-6 h-6 rounded-full grid place-items-center text-[12px] ${ok ? 'bg-emerald-500/15 text-emerald-300' : 'bg-white/5 text-slate-500'}">${ok ? '✓' : '–'}</span><span class="${ok ? 'text-slate-100' : 'text-slate-500'}">${t}</span></div>`).join('')}</div>
        <button class="btn btn-primary w-full mt-6" data-export="LT1">⬇ Export EUDR evidence bundle <span class="font-normal opacity-60">(demo format)</span></button></div>
      <div class="mt-8">${secTitle('Alerts')}${feedHTML('market')}</div>
      ${moreToggle(`<div class="card p-4 overflow-x-auto"><table class="tbl"><thead><tr><th>Waybill</th><th>Plot</th><th>Date</th><th class="text-right">m³</th><th>Why</th></tr></thead><tbody>${D.waybills.filter(w => w.flags.length).slice(0, 6).map(w => `<tr><td class="font-mono text-[12px] text-white">${w.waybill}</td><td>${w.plot}</td><td>${w.date}</td><td class="text-right">${w.m3}</td><td class="text-slate-400">${esc(w.flags.join(', '))}</td></tr>`).join('')}</tbody></table></div><div class="text-[12px] text-slate-500 mt-2">Synthetic waybills.</div>`, 'Show flagged loads')}`);
  },
  replant() {
    const im = D.lt1.images;
    return wrap(header('<span class="text-slate-500">5 ·</span> Replanting', 'Close the loop: prove the forest grows back, plot by plot.') +
      `<div class="grid md:grid-cols-[1fr_1fr] gap-5 items-start">
        <div class="card p-4">${slider(im.ndvi_before, im.ndvi_after, 'GREENNESS · SEP 2025', 'SEP 2026')}<div class="text-[12.5px] text-slate-500 mt-2.5">LT1 vegetation index (NDVI), Sentinel-2. Drag to compare.</div></div>
        <div class="space-y-4">${fact(ndviLast.ndvi.toFixed(2), 'greenness now (NDVI)')}${fact(ndviPre ? ndviPre.toFixed(2) : '–', 'before the cut')}
          <div class="card p-4"><div class="text-[14px] text-slate-300">Canopy is not back yet. Forest OS raises <b class="text-white">“replanting overdue”</b> if it stays low long after a cut.</div><div class="mt-2"><span class="tag demo">overdue rule: demo</span></div></div></div></div>
      <div class="mt-8">${secTitle('Alerts')}${feedHTML('replant')}</div>
      ${moreToggle(`<div class="card p-4"><div class="text-[12px] text-slate-500 mb-2">NDVI of LT1 since ${dshort(D.lt1.ndvi[0].date)}; dashed line = cut seen ${dshort(LT1.cut_seen)}</div>${sparkline(D.lt1.ndvi, 320, 110, LT1.cut_seen)}</div>
        <div class="card p-4 mt-3"><div class="section-title">Roadmap</div><div class="text-[13px] text-slate-400 mt-2 leading-relaxed">Now: LT1 prototype · Q1 2027: winter pilot with a Baltic forest enterprise · 2027: Nordics, thermal and fire sensors · later: tropical regions (Peru and Brazil cases already mapped), EU-wide.</div></div>`)}`);
  },
  authority() {
    const cases = D.peru.filter(c => c.images && c.images.before && c.images.after);
    return wrap(header('Authority view <span class="tag align-middle ml-2">B2G</span>', 'For inspectors and customs: the same engine on real, officially sanctioned cases from Peru. Leads, not proof.') +
      `<div class="grid md:grid-cols-3 gap-5">${cases.map(c => { const bad = !c.id.includes('control'); return `<div class="card p-4 cursor-pointer" data-case="${c.id}">
        ${slider(c.images.before, c.images.after, 'BEFORE', 'AFTER', 'wide')}
        <div class="mt-3.5">${sevChip(bad ? 'critical' : 'ok')}</div>
        <div class="text-white font-semibold text-[16px] mt-2.5 leading-snug">${bad ? 'Papers say harvested. Satellite shows no logging.' : 'Papers say harvested. Satellite confirms it.'}</div>
        <div class="text-[13px] text-slate-500 mt-1">${esc((c.country || '').split('(')[0])}</div></div>`; }).join('')}</div>
      `);
  },
  settings() {
    const row = (t, s, on) => `<div class="flex items-center justify-between py-4 border-b border-white/5"><div><div class="text-white text-[15px] font-medium">${t}</div><div class="text-[13px] text-slate-500">${s}</div></div><div class="switch ${on ? 'on' : ''}" style="${on ? 'background:#16a34a' : ''}"></div></div>`;
    return wrap(header('Settings', 'Demo only, not wired.') + `<div class="card px-6 py-2 max-w-2xl">
      ${row('Critical alerts by SMS and e-mail', 'Inspectors and the procurement lead', true)}${row('Kinéis load tags', 'Satellite IoT messages from load tags and ground sensors', true)}
      ${row('Weather-station fallback', 'Nearest station where there is no sensor', true)}${row('Thermal satellites', 'Landsat thermal now, TRISHNA later', false)}</div>`);
  },
};
function verdictPill(v) { const s = { RED: 'critical', YELLOW: 'warning', GREEN: 'ok' }[v]; return `<span class="sev ${s}"><span class="dot"></span>${v}</span>`; }

// ------------------------------------------------------------------ module visuals
function harvestStrip(compact) {
  const h = D.lt1.harvest;
  const col = { GREEN: '#22c55e', YELLOW: '#f59e0b', RED: '#ef4444' };
  const days = h.days;
  return `<div class="flex gap-1.5 mt-5">${days.map(d => `<div class="hday ${d.today ? 'today' : ''}" style="height:${compact ? 30 : 56}px;background:${col[d.status]}${d.date < today.date ? '55' : ''}" title="${d.date}: ${esc(d.reason)}"></div>`).join('')}</div>
    <div class="flex justify-between text-[11.5px] text-slate-500 mt-2"><span>${dshort(days[0].date)}</span><span class="text-white font-medium">today</span><span>${dshort(days[days.length - 1].date)}</span></div>`;
}
function sparkline(series, w = 320, h = 70, cut) {
  const xs = series.map(s => new Date(s.date).getTime()), ys = series.map(s => s.ndvi);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = 0.2, y1 = 0.9;
  const X = t => (t - x0) / (x1 - x0) * w, Y = v => h - (v - y0) / (y1 - y0) * h;
  const pts = series.map((s, i) => `${X(xs[i]).toFixed(1)},${Y(ys[i]).toFixed(1)}`).join(' ');
  const cx = cut ? X(new Date(cut).getTime()) : null;
  return `<svg viewBox="0 0 ${w} ${h}" class="w-full" preserveAspectRatio="none" style="height:${h}px">
    <defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#22c55e" stop-opacity=".35"/><stop offset="1" stop-color="#22c55e" stop-opacity="0"/></linearGradient></defs>
    ${cx ? `<line x1="${cx}" x2="${cx}" y1="0" y2="${h}" stroke="#ef4444" stroke-dasharray="3 3" stroke-width="1"/>` : ''}
    <polygon points="0,${h} ${pts} ${w},${h}" fill="url(#g)"/><polyline points="${pts}" fill="none" stroke="#4ade80" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
}

// ------------------------------------------------------------------ evidence chain (real SHA-256 in the browser)
async function sha256(s) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); }
async function verifyChain(entries, tamperIdx) {
  let prev = '0'.repeat(64);
  for (let i = 0; i < entries.length; i++) {
    const e = entries[i]; const m3 = i === tamperIdx ? e.m3 - 10 : e.m3;
    const h = await sha256(prev + `${e.date}|${e.waybill}|${Number(m3).toFixed(1)}|${e.buyer}|${e.truck}`);
    if (h !== e.web_hash) return i;
    prev = h;
  }
  return null;
}
const CHAIN_OK = 'Every entry is linked to the one before it.';

// hero + 3 facts + wallet + tamper. `inline` = lifecycle page (no waybill strip)
function evidenceBody(p, a, inline) {
  const r = D.lt1.radar, imgs = D.lt1.images;
  const max = Math.max(p.deposit_m3, p.withdrawn_m3) || 1;
  const bad = p.anchor_ok === false;
  return `<div class="grid ${inline ? 'md:grid-cols-[minmax(0,430px)_1fr]' : 'md:grid-cols-[1.05fr_1fr]'} gap-5 items-start">
      <div>${slider(imgs.before, imgs.after, 'BEFORE · SEP 2025', 'AFTER · SEP 2026')}<div class="text-[11.5px] text-slate-500 mt-2">Sentinel-2, LT1 Kazlų Rūda. Drag to compare.</div></div>
      <div class="space-y-3">${fact(`${p.cut_ha} ha`, 'cut from the forest')}
        ${fact(`18–21 Dec 2025`, 'cut dated by radar')}${fact(`${fmt(p.deposit_m3)} m³`, 'most wood this cut can yield')}</div></div>
    <div class="card p-5 mt-5">
      <div class="flex items-end justify-between gap-3 flex-wrap"><div class="section-title">Wood wallet</div><div class="text-[40px] leading-none font-extrabold tracking-tight tabular-nums ${p.balance_m3 < 0 ? 'text-red-400' : 'text-emerald-300'}">${sgn(p.balance_m3)} m³</div></div>
      <div class="mt-4 space-y-3">
        <div><div class="flex justify-between text-[13px] mb-1.5"><span class="text-slate-400">Satellite deposit</span><span class="text-white font-semibold tabular-nums">${fmt(p.deposit_m3)} m³</span></div><div class="h-3 rounded-full bg-white/5"><div class="h-3 rounded-full bg-emerald-500" style="width:${p.deposit_m3 / max * 100}%"></div></div></div>
        <div><div class="flex justify-between text-[13px] mb-1.5"><span class="text-slate-400">Claimed by waybills</span><span class="text-white font-semibold tabular-nums">${fmt(p.withdrawn_m3)} m³</span></div><div class="h-3 rounded-full bg-white/5"><div class="h-3 rounded-full bg-red-500" style="width:${p.withdrawn_m3 / max * 100}%"></div></div></div></div>
      <div class="flex items-center gap-4 flex-wrap mt-5 pt-4 border-t border-white/5">
        <span class="chain-badge ${bad ? 'bad' : 'ok'}" data-badge>${bad ? '❌ BROKEN' : '✅ INTACT'}</span>
        <label class="flex items-center gap-3 cursor-pointer select-none ml-auto"><div class="switch" data-tamper="${p.id}"></div><span class="text-[14px] text-slate-200">Tamper with a waybill</span></label></div>
      <div class="text-[12.5px] text-slate-500 mt-2.5" data-chainmsg>${CHAIN_OK}</div></div>`;
}
function detailsLT1(p, a) {
  const r = D.lt1.radar, wb = a.waybill ? D.waybills.find(w => w.waybill === a.waybill) : null, entry = a.waybill ? p.entries.find(e => e.waybill === a.waybill) : null;
  return `${wb ? `<div class="card p-4 mb-3 text-[13px] text-slate-300">${wb.waybill} · ${dshort(wb.date)} · ${wb.m3} m³ ${esc(wb.species)} · truck ${esc(wb.truck)}<div class="text-slate-500 mt-1">Buyer: ${esc(wb.buyer)}${entry && entry.note ? ` · ${esc(entry.note)}` : ''}</div></div>` : ''}
    <div class="card p-4 text-[13px] text-slate-400 leading-relaxed">${D.lt1.n_clear_scenes} clear Sentinel-2 scenes. Sentinel-1 VH backscatter dropped ${r.vh_drop_db} dB against the surrounding forest between ${r.last_radar_before} and ${r.first_radar_after} (${r.n_scenes} scenes). Deposit = ${p.cut_ha} ha × 350 m³/ha, the generous end of the yield range.
      <div class="hash mt-3 break-all">chain head ${p.chain_head}</div></div>
    <div class="card p-3 mt-3"><div id="detailMap" class="h-48 rounded-xl"></div></div>
    <div class="text-[12px] text-slate-500 mt-3">Satellite evidence is real. Waybills are synthetic: a fictional laundering scenario, not real companies.</div>`;
}

// ------------------------------------------------------------------ detail drawer
function detailHTML(a) {
  const m = MOD[a.module];
  let body = '', det = '';
  const p = P[a.plot];
  if (a.kind === 'lt1') {
    const wb = a.waybill ? D.waybills.find(w => w.waybill === a.waybill) : null;
    body = (wb ? `<div class="card p-4 mb-5 flex items-center gap-4"><div class="px-3.5 py-2 rounded-xl bg-red-600 text-white text-[20px] font-extrabold tracking-wide">RED</div><div class="text-[14px] text-slate-300 leading-snug"><b class="text-white">${wb.waybill}</b> · ${wb.m3} m³ ${esc(wb.species)} · ${dshort(wb.date)}<br><span class="text-slate-400">Do not accept this load.</span></div></div>` : '') + evidenceBody(p, a);
    det = detailsLT1(p, a);
  } else if (a.kind === 'harvest') {
    body = `<div class="card p-5"><div class="text-white font-bold text-[20px] leading-snug">${esc(D.lt1.harvest.recommendation)}</div>${harvestStrip(false)}</div>`;
    det = `<div class="card p-4 text-[13px] text-slate-400">Today: ${esc(today.reason)}. Source: ${esc(D.lt1.harvest.source)}. Thresholds are assumptions.</div>`;
  } else if (a.kind === 'regrowth') {
    body = `<div class="grid md:grid-cols-[1.05fr_1fr] gap-5 items-start"><div>${slider(D.lt1.images.ndvi_before, D.lt1.images.ndvi_after, 'GREENNESS · SEP 2025', 'SEP 2026')}</div>
      <div class="space-y-3">${fact(ndviLast.ndvi.toFixed(2), 'greenness now (NDVI)')}${fact(ndviPre ? ndviPre.toFixed(2) : '–', 'before the cut')}${fact('Not yet', 'canopy back')}</div></div>`;
    det = `<div class="card p-4">${sparkline(D.lt1.ndvi, 320, 100, LT1.cut_seen)}</div>`;
  } else if (a.kind === 'beetle') {
    body = `<div class="card p-6"><div class="text-[22px] font-bold text-white">No stress signal around LT1</div><div class="text-[14px] text-slate-400 mt-2">The forest ring around the plot looks the same as in other years.</div></div>`;
    det = `<div class="card p-4 text-[13px] text-slate-400">${esc(D.lt1.beetle.message)} ${fmt(D.lt1.beetle.n_scenes)} Sentinel-2 dates. Thresholds unvalidated, no spruce mask.</div>`;
  } else if (a.kind === 'fire') {
    body = `<div class="card p-6"><span class="tag demo">demo</span><div class="text-[22px] font-bold text-white mt-3">Thermal satellites + Kinéis ground sensors</div><div class="text-[14px] text-slate-400 mt-2">Heat anomalies from Landsat thermal (TRISHNA later), confirmed by low-cost sensors over Kinéis satellite IoT. Nearby weather stations are the fallback where there is no sensor.</div></div>`;
    det = `<div class="card p-4 text-[13px] text-slate-400">No fire readings in this prototype yet. This alert type shows what the feed will carry.</div>`;
  } else if (a.kind === 'peru') {
    const c = peru[a.caseId], mv = c.moved_without_authorisation_m3 || {}, bad = !a.caseId.includes('control');
    body = `<div class="grid md:grid-cols-[1.05fr_1fr] gap-5 items-start"><div>${slider(c.images.before, c.images.after, 'BEFORE', 'AFTER')}</div>
      <div class="space-y-3">${fact(esc((c.official_status || '').split('(')[0].replace('OSINFOR ', '')), 'official status', bad ? 'text-red-300 !text-[22px]' : 'text-emerald-300 !text-[22px]')}
        ${mv.total ? fact(`${fmt(mv.total)} m³`, 'moved without authorisation') : ''}${fact(esc((c.country || '').split('(')[0]), 'location', '!text-[22px]')}</div></div>`;
    det = `<div class="card p-4 text-[13px] text-slate-300 leading-relaxed">${esc(c.satellite_reading)}</div>
      <div class="card p-4 mt-3 text-[13px] text-slate-400">Permit ${esc(c.permit_title || '')} ${c.holder ? '· ' + esc(c.holder) : ''}${c.field_supervision ? ` · field supervision ${esc(c.field_supervision)}` : ''}</div>
      <div class="text-[12px] text-slate-500 mt-3">Real case, public OSINFOR data. A lead for inspectors, not proof.</div>`;
  }
  const actions = a.module === 'authority' ? ['Open case file', 'Share with customs'] : ['Escalate to inspector', 'Mark reviewed'];
  const canExport = a.kind === 'lt1';
  return `<div class="sticky top-0 z-10 bg-ink-900/95 backdrop-blur border-b border-white/5 px-5 lg:px-7 py-4">
      <div class="flex items-center gap-2">${sevChip(a.sev)}<span class="text-[12.5px] text-slate-500">${m.name}</span>${a.demo ? '<span class="tag demo">demo</span>' : ''}
        <button id="closeDrawer" class="ml-auto p-1.5 rounded-lg hover:bg-white/5 text-slate-400" aria-label="Close"><svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>
      <h2 class="text-[22px] font-bold text-white mt-2 leading-snug">${esc(a.title)}</h2>
      <div class="text-[14px] text-slate-400 mt-1">${esc(a.sub)}</div></div>
    <div class="px-5 lg:px-7 pt-6 pb-4">${body}<div class="mt-5 pb-2">${moreToggle(det)}</div></div>
    <div class="sticky bottom-0 z-10 bg-ink-900/95 backdrop-blur border-t border-white/5 px-5 lg:px-7 py-3.5 flex flex-wrap gap-2.5">
        <button class="btn btn-danger" data-act="${actions[0]}">${actions[0]}</button>
        <button class="btn btn-ghost" data-act="${actions[1]}">${actions[1]}</button>
        ${canExport ? `<button class="btn btn-ghost" data-export="${a.plot}">⬇ EUDR bundle <span class="text-slate-500 font-normal">(demo)</span></button>` : ''}</div>`;
}
function openAlert(id, push = true) {
  const a = A.find(x => x.id === id); if (!a) return;
  if (!arrived.includes(id)) { arrived.unshift(id); const qi = queue.indexOf(id); if (qi >= 0) queue.splice(qi, 1); }
  current.alert = id;
  const dr = $('#drawer'); dr.innerHTML = detailHTML(a); dr.scrollTop = 0; dr.dataset.plot = a.plot || '';
  dr.classList.remove('translate-x-full'); $('#overlay').classList.remove('hidden');
  if (push && location.hash !== '#alert/' + id) history.pushState(null, '', '#alert/' + id);
  document.querySelectorAll('.alert').forEach(el => el.classList.toggle('selected', el.dataset.alert === id));
}
function closeDrawer(push = true) {
  $('#drawer').classList.add('translate-x-full'); $('#overlay').classList.add('hidden'); current.alert = null;
  document.querySelectorAll('.alert.selected').forEach(el => el.classList.remove('selected'));
  if (push && location.hash.startsWith('#alert/')) history.pushState(null, '', '#' + current.view);
}
async function onTamper(sw) {
  sw.classList.toggle('on'); const p = P[sw.dataset.tamper], root = sw.closest('.card');
  const bad = await verifyChain(p.entries, sw.classList.contains('on') ? Math.min(5, p.entries.length - 1) : -1);
  const b = root.querySelector('[data-badge]');
  b.className = 'chain-badge ' + (bad === null ? 'ok' : 'bad'); b.textContent = bad === null ? '✅ INTACT' : '❌ BROKEN';
  root.querySelector('[data-chainmsg]').innerHTML = bad === null ? CHAIN_OK : `<span class="text-red-200">Entry #${bad} changed, so every later entry is invalid. A changed document is detected.</span>`;
}

// ------------------------------------------------------------------ export (demo bundle)
function exportBundle(id) {
  const p = P[id];
  const bundle = { type: 'FeatureCollection', document_type: 'Forest OS DEMO evidence bundle in EUDR shape',
    disclaimer: 'DEMO only: NOT an official EUDR due-diligence statement or TRACES filing. Leads, not proof.',
    features: [{ type: 'Feature', geometry: p.geometry, properties: { commodity: 'wood', hs_heading: '4403', production_place: p.name,
      data_labels: p.real_satellite ? 'REAL Sentinel-2 + SYNTHETIC waybills' : 'SYNTHETIC', cut_ha: p.cut_ha, last_intact: p.last_intact, first_cut_seen: p.cut_seen,
      deposit_m3: p.deposit_m3, claimed_m3: p.withdrawn_m3, balance_m3: p.balance_m3, verdict: p.verdict, chain_head_sha256: p.chain_head } }],
    evidence_chain: p.entries.map(({ i, date, waybill, m3, balance, status, note, hash, prev }) => ({ i, date, waybill, m3, balance, status, note, hash, prev })) };
  const url = URL.createObjectURL(new Blob([JSON.stringify(bundle, null, 1)], { type: 'application/geo+json' }));
  Object.assign(document.createElement('a'), { href: url, download: `forestos_eudr_demo_${id}.geojson` }).click();
  toast('EUDR evidence bundle exported (demo format)');
}
function toast(msg) { const t = $('#toast'); t.innerHTML = `<div class="card px-4 py-2.5 text-sm text-white flex items-center gap-2"><span class="text-emerald-300">✓</span>${esc(msg)}</div>`; t.classList.remove('hidden'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.add('hidden'), 2600); }

// ------------------------------------------------------------------ routing
function render() {
  renderNav();
  $('#view').innerHTML = (VIEWS[current.view] || VIEWS.overview)();
  if (current.view === 'overview') mountMap('miniMap', ['LT1', 'A', 'B', 'C', 'D'], { mini: true, maxZoom: 13, pad: 28 });
  fresh = new Set();
}
function route() {
  const h = location.hash.slice(1);
  if (h.startsWith('alert/')) {
    const id = decodeURIComponent(h.slice(6)); const a = A.find(x => x.id === id);
    if (a && !$('#view').innerHTML) { current.view = 'overview'; render(); }
    openAlert(id, false); return;
  }
  closeDrawer(false);
  current.view = MOD[h] ? h : 'overview'; render(); $('#view').scrollTop = 0; $('#mnav').classList.add('hidden');
}
window.addEventListener('hashchange', route);
document.addEventListener('input', e => { if (e.target.matches('.ba input')) e.target.parentElement.style.setProperty('--x', e.target.value + '%'); });
document.addEventListener('click', e => {
  const mb = e.target.closest('[data-more]'); if (mb) { const box = mb.nextElementSibling; box.classList.toggle('hidden'); mb.firstElementChild.textContent = box.classList.contains('hidden') ? '▾' : '▴';
    const dm = box.querySelector('#detailMap'); if (dm && !box.classList.contains('hidden')) { const pl = $('#drawer').dataset.plot; if (pl) mountMap('detailMap', [pl], { maxZoom: 16, pad: 20 }); } return; }
  const tp = e.target.closest('[data-tamper]'); if (tp) { onTamper(tp); return; }
  const al = e.target.closest('[data-alert]'); if (al) { openAlert(al.dataset.alert); return; }
  const sv = e.target.closest('[data-sev]'); if (sv) { filter.sev = sv.dataset.sev; render(); return; }
  const ex = e.target.closest('[data-export]'); if (ex) { exportBundle(ex.dataset.export); return; }
  const ac = e.target.closest('[data-act]'); if (ac) { toast(`${ac.dataset.act}: done (demo)`); return; }
  const cs = e.target.closest('[data-case]'); if (cs && !e.target.closest('.ba')) { const a = A.find(x => x.caseId === cs.dataset.case); if (a) openAlert(a.id); return; }
  if (e.target.closest('#closeDrawer') || e.target.id === 'overlay') { closeDrawer(); return; }
  if (e.target.closest('#menuBtn')) { $('#mnav').classList.remove('hidden'); return; }
  if (e.target.closest('[data-close]')) $('#mnav').classList.add('hidden');
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); if (e.key === '/' && document.activeElement !== $('#search')) { e.preventDefault(); $('#search').focus(); } });
$('#search').addEventListener('input', e => { filter.q = e.target.value; render(); const s = $('#search'); s.focus(); });
$('#satStatus').innerHTML = `<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M4 20 20 4M14 4h6v6"/></svg>Sentinel-2 ${dshort(ndviLast.date).replace(' 2026', '')} · Sentinel-1 ${dshort(D.lt1.s1_last).replace(' 2026', '')}`;

const params = new URLSearchParams(location.search);
const replayMs = params.has('still') ? 0 : 9000;
if (params.has('still')) queue.splice(0).forEach(id => arrived.push(id));
function tick() {
  if (!queue.length) return;
  const id = queue.pop(); arrived.unshift(id); fresh.add(id);
  if (!current.alert) { const st = $('#view').scrollTop; render(); $('#view').scrollTop = st; } else renderNav();
  if (queue.length) setTimeout(tick, replayMs);
}
route();
if (replayMs) setTimeout(tick, 4000);
})();
