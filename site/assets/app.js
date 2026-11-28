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
const ndviPre = ndviBefore.length ? (a => a[Math.floor(a.length / 2)])(ndviBefore.slice(-6).map(x => x.ndvi).sort()) : null;  // median of the last 6 clear pre-cut scenes
const lt1Waybills = D.waybills.filter(w => w.plot === 'LT1');
const lastLT1 = lt1Waybills.map(w => w.date).sort().pop();
const kLoc = D.kineis_demo.find(r => (r.location || '').startsWith('FLAG'));
const kForged = D.kineis_demo.find(r => r.result === 'REJECTED');
const peru = Object.fromEntries(D.peru.map(c => [c.id, c]));
const dup = (() => { const seen = {}; for (const w of D.waybills) { const k = w.truck + w.date + w.m3; if (seen[k]) return [seen[k], w]; seen[k] = w; } return null; })();
const W1001 = D.waybills.find(w => w.waybill === 'W-1001');

const A = [];
const add = a => A.push({ sources: [], demo: false, synthetic: false, ...a });
add({ id: 'lt1-overdraft', sev: 'critical', module: 'transport', plot: 'LT1', kind: 'lt1', time: lastLT1,
  title: `Overdraft: LT1 Kazlų Rūda, ${sgn(LT1.balance_m3)} m³`,
  sub: `Waybills claim ${fmt(LT1.claimed_m3)} m³; a ${LT1.cut_ha} ha cut yields at most ${fmt(LT1.deposit_m3)} m³ (${(LT1.claimed_m3 / LT1.deposit_m3).toFixed(1)}×).`,
  sources: ['Sentinel-2', 'Sentinel-1', 'Waybill'] });
add({ id: 'W-1001', sev: 'critical', module: 'transport', plot: 'LT1', kind: 'lt1', waybill: 'W-1001', time: W1001.date,
  title: 'Load before cut detected · W-1001',
  sub: `Waybill dated ${dshort(W1001.date)}, but Sentinel-2 still saw standing forest on ${dshort(LT1.last_intact)}.`,
  sources: ['Sentinel-2', 'Waybill'] });
if (dup) add({ id: 'dup', sev: 'critical', module: 'transport', plot: dup[1].plot, kind: 'lt1', waybill: dup[1].waybill, time: dup[1].date,
  title: `Paperwork reused: ${dup[1].waybill} copies ${dup[0].waybill}`,
  sub: `Same truck ${dup[1].truck}, same day, same ${dup[1].m3} m³, presented twice.`, sources: ['Waybill'] });
add({ id: 'harvest-lt1', sev: today && today.status === 'GREEN' ? 'ok' : (today && today.status === 'RED' ? 'critical' : 'warning'), module: 'harvest', plot: 'LT1', kind: 'harvest', time: today?.date,
  title: 'Harvest window: ground not frozen, high soil-damage risk',
  sub: `LT1 today: ${today ? today.reason : ''}. ${D.lt1.harvest?.recommendation || ''}`, sources: ['Open-Meteo', 'Sentinel-1'] });
if (kLoc) add({ id: 'kineis-loc', sev: 'warning', module: 'transport', plot: 'A', kind: 'kineis', time: (kLoc.time_utc || '').slice(0, 10),
  title: 'Kinéis load event: location outside plot', sub: `Doppler fix ${kLoc.location.replace('FLAG ', '').replace(/[()]/g, '')} from Plot A, outside the 250 m tolerance.`,
  sources: ['Kinéis'], demo: true, synthetic: true, row: kLoc });
add({ id: 'regrowth-lt1', sev: 'info', module: 'replant', plot: 'LT1', kind: 'regrowth', time: ndviLast.date,
  title: 'Regrowth watch: LT1 canopy not back yet',
  sub: `NDVI ${ndviLast.ndvi.toFixed(2)} on ${dshort(ndviLast.date)} vs ${ndviPre ? ndviPre.toFixed(2) : '—'} before the cut. Replanting check scheduled.`, sources: ['Sentinel-2'] });
add({ id: 'vq', sev: 'critical', module: 'authority', kind: 'peru', caseId: 'peru-vq-arco-iris', time: '2017-08-01',
  title: 'Papers say harvested, satellite shows no logging · VQ Arco Iris',
  sub: `Peru, OSINFOR red list. ${fmt(peru['peru-vq-arco-iris'].moved_without_authorisation_m3.total, 1)} m³ moved without authorisation.`, sources: ['Landsat 8', 'Sentinel-2', 'OSINFOR'] });
add({ id: 'beetle-lt1', sev: D.lt1.beetle?.flag === 'GREEN' ? 'ok' : 'warning', module: 'plan', plot: 'LT1', kind: 'beetle', time: D.lt1.beetle?.last,
  title: 'Bark-beetle watch: LT1 forest ring stable', sub: D.lt1.beetle?.message || '', sources: ['Sentinel-2'] });
add({ id: 'fire-demo', sev: 'warning', module: 'plan', plot: 'B', kind: 'fire', time: D.generated, demo: true,
  title: 'Fire risk high: Plot B (thermal + IoT)', sub: 'Illustrative alert type. No thermal or fire-sensor readings in this prototype yet.', sources: ['Landsat thermal', 'Kinéis IoT', 'Weather'] });
add({ id: 'plotC', sev: 'critical', module: 'transport', plot: 'C', kind: 'plot', time: D.waybills.filter(w => w.plot === 'C').map(w => w.date).sort().pop(), synthetic: true,
  title: `Overdraft: Plot C, ${sgn(P.C.balance_m3)} m³`, sub: P.C.reasons[0], sources: ['Waybill'] });
add({ id: 'plotD', sev: 'critical', module: 'transport', plot: 'D', kind: 'plot', time: D.waybills.filter(w => w.plot === 'D').map(w => w.date).sort().pop(), synthetic: true,
  title: 'Waybills on uncut forest: Plot D', sub: P.D.reasons[0], sources: ['Waybill'] });
add({ id: 'eudr', sev: 'info', module: 'market', plot: 'LT1', kind: 'lt1', time: D.generated,
  title: 'EUDR evidence bundle ready for LT1', sub: 'Geolocation polygon + SHA-256 evidence chain. EUDR applies from 30 Dec 2026 (large and medium operators).', sources: ['EUDR'] });
add({ id: 'age-demo', sev: 'info', module: 'plan', kind: 'age', time: D.generated, demo: true,
  title: 'Mature stand: plan responsible harvest + replanting', sub: 'Mature stands sequester less carbon. Stand-age layer (forest cadastre) not connected yet.', sources: ['Forest cadastre'] });
if (kForged) add({ id: 'kineis-forged', sev: 'warning', module: 'transport', plot: 'A', kind: 'kineis', time: (kForged.time_utc || D.generated).slice(0, 10), demo: true, synthetic: true, row: kForged,
  title: 'Load tag rejected: signature mismatch', sub: 'A load message was changed after signing. It never reaches the wallet.', sources: ['Kinéis'] });
add({ id: 'ata', sev: 'critical', module: 'authority', kind: 'peru', caseId: 'peru-atahualpa', time: '2018-11-13',
  title: 'Papers say harvested, satellite shows no logging · Atahualpa',
  sub: `Peru, OSINFOR red list, permit revoked. ${fmt(peru['peru-atahualpa'].moved_without_authorisation_m3.total, 1)} m³ moved without authorisation.`, sources: ['Sentinel-2', 'OSINFOR'] });
add({ id: 'plotB', sev: 'warning', module: 'market', plot: 'B', kind: 'plot', synthetic: true, time: D.waybills.filter(w => w.plot === 'B').map(w => w.date).sort().pop(),
  title: `Low balance: Plot B, ${fmt(P.B.balance_m3)} m³ left`, sub: P.B.reasons[0], sources: ['Waybill'] });
add({ id: 'permit-demo', sev: 'info', module: 'harvest', kind: 'permit', time: D.generated, demo: true,
  title: 'Permit check: VMT felling-permit register', sub: 'Lithuanian felling permits are public (VMT). Automatic match with detected cuts is on the roadmap.', sources: ['VMT register'] });
add({ id: 'replant-demo', sev: 'warning', module: 'replant', kind: 'replantdemo', time: D.generated, demo: true,
  title: 'Replanting overdue: plot cut 2 yrs ago, no regrowth', sub: 'Illustrative alert type: fires when NDVI stays low long after a cut.', sources: ['Sentinel-2'] });
add({ id: 'plotA', sev: 'ok', module: 'market', plot: 'A', kind: 'plot', synthetic: true, time: D.waybills.filter(w => w.plot === 'A').map(w => w.date).sort().pop(),
  title: `Balanced: Plot A, ${fmt(P.A.balance_m3)} m³ left`, sub: P.A.reasons[0], sources: ['Waybill'] });
add({ id: 'control', sev: 'ok', module: 'authority', kind: 'peru', caseId: 'peru-control-logged', time: '2024-09-01',
  title: 'Satellite confirms logging · PC 16 control (Peru)', sub: 'OSINFOR green list: the permitted harvest is visible from space.', sources: ['Sentinel-2', 'OSINFOR'] });

const SEV_ORDER = { critical: 0, warning: 1, info: 2, ok: 3 };
const SEV_COLOR = { critical: '#ef4444', warning: '#f59e0b', info: '#38bdf8', ok: '#22c55e' };
const SEV_LABEL = { critical: 'Critical', warning: 'Warning', info: 'Info', ok: 'OK' };

// live replay: the last few alerts "arrive" one by one (clearly a demo replay of real findings)
const QUEUED = new Set(['vq', 'W-1001', 'kineis-loc']);
let arrived = A.filter(a => !QUEUED.has(a.id)).map(a => a.id);
const queue = A.filter(a => QUEUED.has(a.id)).map(a => a.id).reverse();
let fresh = new Set();
let filter = { sev: 'all', module: 'all', q: '' };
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
function alertCard(a) {
  const m = MOD[a.module];
  return `<div class="alert ${fresh.has(a.id) ? 'enter' : ''} ${current.alert === a.id ? 'selected' : ''}" style="--sev:${SEV_COLOR[a.sev]}" data-alert="${a.id}">
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 flex-wrap">${sevChip(a.sev)}<span class="tag module">${m.step ? m.step + ' · ' : ''}${m.name}</span>
        ${fresh.has(a.id) ? '<span class="tag" style="color:#86efac;border-color:rgba(74,222,128,.3)">NEW</span>' : ''}
        ${a.demo ? '<span class="tag demo">demo</span>' : ''}<span class="ml-auto text-[11.5px] text-slate-500 tabular-nums">${a.time ? dshort(a.time) : ''}</span></div>
      <div class="mt-2 text-[14.5px] font-semibold text-white leading-snug">${esc(a.title)}</div>
      <div class="mt-1 text-[13px] text-slate-400 leading-relaxed">${esc(a.sub)}</div>
      <div class="mt-2.5 flex gap-1.5 flex-wrap">${a.sources.map(s => `<span class="tag">${s}</span>`).join('')}${a.synthetic ? '<span class="tag">synthetic</span>' : ''}</div>
    </div>
    <svg class="w-4 h-4 text-slate-600 self-center shrink-0 hidden sm:block" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="m9 6 6 6-6 6"/></svg>
  </div>`;
}
function visibleAlerts(module) {
  const q = filter.q.toLowerCase();
  return arrived.map(id => A.find(a => a.id === id)).filter(a =>
    (module ? a.module === module : (filter.module === 'all' || a.module === filter.module)) &&
    (filter.sev === 'all' || a.sev === filter.sev) &&
    (!q || (a.title + a.sub + (a.plot || '') + (a.waybill || '') + a.sources.join(' ')).toLowerCase().includes(q)));
}
function feedHTML(module) {
  const list = visibleAlerts(module);
  const sevs = ['all', 'critical', 'warning', 'info', 'ok'];
  const counts = Object.fromEntries(sevs.map(s => [s, arrived.map(id => A.find(a => a.id === id)).filter(a => (!module || a.module === module) && (s === 'all' || a.sev === s)).length]));
  return `<div class="flex items-center gap-1.5 flex-wrap mb-3">
      ${sevs.map(s => `<button class="px-2.5 py-1 rounded-lg text-[12px] font-medium border ${filter.sev === s ? 'bg-white/10 border-white/15 text-white' : 'border-transparent text-slate-400 hover:text-white'}" data-sev="${s}">${s === 'all' ? 'All' : SEV_LABEL[s]} <span class="text-slate-500">${counts[s]}</span></button>`).join('')}
      <span class="ml-auto text-[11px] text-slate-500 hidden sm:flex items-center gap-1.5"><span class="pulse"></span>live replay of real findings · demo</span>
    </div>
    <div class="space-y-2.5" id="feed">${list.map(alertCard).join('') || '<div class="text-sm text-slate-500 p-6 text-center card">No alerts match.</div>'}</div>`;
}
function kpis() {
  const crit = arrived.map(id => A.find(a => a.id === id)).filter(a => a.sev === 'critical').length;
  const k = D.kpis;
  const items = [
    ['Loads checked', fmt(k.loads_checked), 'waybills vs satellite'],
    ['Critical alerts', crit, 'across all modules', 'text-red-300'],
    ['m³ on flagged loads', fmt(k.m3_flagged), `${k.red_waybills} waybills`],
    ['Plots overdrawn', `${k.overdrawn_plots}<span class="text-slate-500 text-lg font-semibold">/${k.plots_monitored}</span>`, 'LT1 real · A–D synthetic'],
    ['Sentinel scenes used', fmt(D.lt1.n_clear_scenes + D.lt1.radar.n_scenes + D.lt1.beetle.n_scenes), 'S2 + S1 for LT1'],
  ];
  return `<div class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">${items.map(([l, v, s, c], i) => `
    <div class="card px-4 py-3.5 ${i === 4 ? 'hidden md:block' : ''}"><div class="text-[12px] text-slate-400 font-medium">${l}</div><div class="kpi-val mt-1 ${c || ''}">${v}</div><div class="text-[11.5px] text-slate-500 mt-0.5">${s}</div></div>`).join('')}</div>`;
}
function ecosystem() {
  const steps = MODULES.filter(m => m.step);
  const desc = { plan: 'Stand age · beetle · fire risk', harvest: 'Frozen / dry ground windows', transport: 'Wood wallet · load tags', market: 'EUDR evidence · buyers', replant: 'NDVI regrowth tracking' };
  return `<div class="card p-4 lg:p-5">
    <div class="flex items-center justify-between mb-4"><div><div class="section-title">One ecosystem</div><div class="text-white font-semibold mt-1">The whole forest lifecycle on one data layer</div></div>
      <div class="hidden md:flex gap-1.5"><span class="tag">Sentinel-1/2</span><span class="tag">Landsat thermal</span><span class="tag">Kinéis IoT</span><span class="tag">Weather</span></div></div>
    <div class="flex md:grid md:grid-cols-5 gap-2.5 relative overflow-x-auto -mx-1 px-1 pb-1 snap-x">${steps.map((m, i) => {
      const n = A.filter(a => a.module === m.id && arrived.includes(a.id));
      const worst = n.sort((x, y) => SEV_ORDER[x.sev] - SEV_ORDER[y.sev])[0];
      return `<a href="#${m.id}" class="eco-node card p-3.5 block relative overflow-hidden min-w-[150px] md:min-w-0 snap-start">
        <div class="absolute inset-x-0 top-0 h-0.5" style="background:${worst ? SEV_COLOR[worst.sev] : '#334155'}"></div>
        <div class="flex items-center gap-2"><span class="w-6 h-6 rounded-md grid place-items-center text-[11px] font-bold bg-white/5 text-slate-300">${m.step}</span>
          <svg class="w-4 h-4 text-slate-500" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${m.icon}"/></svg>${i < steps.length - 1 ? '<span class="ml-auto text-slate-600 hidden md:inline">→</span>' : ''}</div>
        <div class="mt-2.5 text-[13.5px] font-semibold text-white leading-tight">${m.name}</div>
        <div class="text-[11.5px] text-slate-500 mt-0.5">${m.sub ? `<span class="text-emerald-300/80">${m.sub}</span> · ` : ''}${desc[m.id]}</div>
        <div class="mt-2.5 text-[11.5px] ${worst && worst.sev === 'critical' ? 'text-red-300' : 'text-slate-400'}">${n.length} alert${n.length === 1 ? '' : 's'}</div></a>`;
    }).join('')}</div></div>`;
}

// ------------------------------------------------------------------ maps
const maps = {};
function plotLayer(p) {
  const sev = { RED: '#ef4444', YELLOW: '#f59e0b', GREEN: '#22c55e' }[p.verdict];
  const coords = p.geometry.coordinates[0].map(([x, y]) => [y, x]);
  return L.polygon(coords, { color: sev, weight: 2, fillOpacity: .25 }).bindTooltip(`<b>${esc(p.name)}</b><br>${p.verdict} · balance ${sgn(p.balance_m3)} m³${p.real_satellite ? '' : ' · synthetic'}`);
}
function mountMap(el, ids, opts = {}) {
  if (!window.L || !document.getElementById(el)) return;
  if (maps[el]) { maps[el].remove(); }
  const m = L.map(el, { zoomControl: !opts.mini, attributionControl: true, scrollWheelZoom: !opts.mini });
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(m);
  const layers = ids.map(id => plotLayer(P[id]).addTo(m));
  if (opts.mini) ids.forEach(id => { const p = P[id], c = p.geometry.coordinates[0]; const lat = c.reduce((s, x) => s + x[1], 0) / c.length, lon = c.reduce((s, x) => s + x[0], 0) / c.length;
    const col = { RED: '#ef4444', YELLOW: '#f59e0b', GREEN: '#22c55e' }[p.verdict];
    L.marker([lat, lon], { icon: L.divIcon({ className: '', html: `<div class="pin" style="--c:${col}"><span>${p.id}</span></div>`, iconSize: [0, 0] }) }).addTo(m).on('click', () => { const a = A.find(x => x.plot === id && ['lt1', 'plot'].includes(x.kind)); if (a) openAlert(a.id); }); });
  if (opts.peru) D.peru.filter(c => c.map_center).forEach(c => {
    const cc = typeof c.map_center === 'string' ? JSON.parse(c.map_center) : c.map_center;
    const col = c.id.includes('control') ? '#22c55e' : '#ef4444';
    L.marker([cc[1], cc[0]], { icon: L.divIcon({ className: '', html: `<div class="pin" style="--c:${col}"><span>${esc(c.id.replace('peru-', '').replace(/-/g, ' '))}</span></div>`, iconSize: [0, 0] }) }).addTo(m)
      .on('click', () => { const a = A.find(x => x.caseId === c.id); if (a) openAlert(a.id); });
  });
  if (opts.peru) layers.length = 0;
  if (opts.peru) D.peru.filter(c => c.map_center).forEach(c => { const cc = typeof c.map_center === 'string' ? JSON.parse(c.map_center) : c.map_center; layers.push(L.marker([cc[1], cc[0]])); });
  const g = L.featureGroup(layers);
  m.fitBounds(g.getBounds(), { padding: [opts.pad || 30, opts.pad || 30], maxZoom: opts.maxZoom || 16 });
  maps[el] = m;
  setTimeout(() => { m.invalidateSize(); m.fitBounds(g.getBounds(), { padding: [opts.pad || 30, opts.pad || 30], maxZoom: opts.maxZoom || 16 }); }, 60);
}

// ------------------------------------------------------------------ views
const header = (title, sub, right = '') => `<div class="flex items-end justify-between gap-4 flex-wrap mb-5"><div>
  <h1 class="text-[22px] lg:text-[26px] font-bold tracking-tight text-white">${title}</h1><p class="text-sm text-slate-400 mt-1 max-w-2xl">${sub}</p></div>${right}</div>`;
const wrap = inner => `<div class="max-w-[1400px] mx-auto px-4 lg:px-8 py-6 lg:py-7">${inner}
  <div class="text-center text-[11.5px] text-slate-600 mt-10 pb-4">Real Sentinel data · synthetic waybills · demo. Forest OS is a hackathon prototype; alerts marked "demo" have no real data behind them yet.</div></div>`;

const VIEWS = {
  overview() {
    return wrap(header(`Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 18 ? 'afternoon' : 'evening'}, Pijus`, 'Forest OS watches every plot from plan to replanting. LoadProof, the supply-chain module, checks each load against what satellites saw.',
      `<a href="#transport" class="btn btn-ghost">Open LoadProof →</a>`) + kpis() + `<div class="mt-5 hidden md:block">${ecosystem()}</div>
      <div class="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_380px] gap-5 mt-5">
        <section class="min-w-0"><div class="flex items-center justify-between mb-3"><h2 class="text-[15px] font-semibold text-white">Alert feed <span class="text-slate-500 font-normal">· all modules</span></h2></div>${feedHTML()}
          <div class="mt-5 md:hidden">${ecosystem()}</div></section>
        <aside class="space-y-4">
          <div class="card p-3"><div class="flex items-center justify-between px-1 pb-2"><div class="section-title">Plots</div><a href="#plan" class="text-[12px] text-slate-400 hover:text-white">Details →</a></div><div id="miniMap" class="h-64 rounded-xl"></div>
            <div class="flex gap-3 px-1 pt-2.5 text-[11px] text-slate-500"><span><span class="inline-block w-2 h-2 rounded-full bg-red-500 mr-1"></span>overdrawn</span><span><span class="inline-block w-2 h-2 rounded-full bg-amber-500 mr-1"></span>low</span><span><span class="inline-block w-2 h-2 rounded-full bg-green-500 mr-1"></span>ok</span><span class="ml-auto">A–D synthetic</span></div></div>
          ${harvestCard(true)}
          ${regrowthCard(true)}
        </aside></div>`);
  },
  plan() {
    return wrap(header('<span class="text-slate-500">1 ·</span> Plan & health', 'Know each stand before you cut: age, pests, fire risk. Built on a complex sensing stack, not optical images alone.') +
      `<div class="grid lg:grid-cols-3 gap-4">${beetleCard()}${fireCard()}${ageCard()}</div>
       <div class="mt-5">${stackCard()}</div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Plan & health alerts</h2>${feedHTML('plan')}</div>`);
  },
  harvest() {
    return wrap(header('<span class="text-slate-500">2 ·</span> Harvest', 'Cut when the ground is frozen or dry: fewer idle machine days, least soil damage. Permits checked against what the satellite sees.') +
      `<div class="grid lg:grid-cols-[1.6fr_1fr] gap-4">${harvestCard(false)}${permitCard()}</div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Harvest alerts</h2>${feedHTML('harvest')}</div>`);
  },
  transport() {
    const rows = D.plots.map(p => `<tr class="cursor-pointer" data-plot="${p.id}"><td class="font-medium text-white">${esc(p.name)} ${p.real_satellite ? '<span class="tag real ml-1">real satellite</span>' : '<span class="tag ml-1">synthetic</span>'}</td>
      <td>${verdictPill(p.verdict)}</td><td class="tabular-nums text-right">${fmt(p.deposit_m3)}</td><td class="tabular-nums text-right">${fmt(p.withdrawn_m3)}</td>
      <td class="tabular-nums text-right font-semibold ${p.balance_m3 < 0 ? 'text-red-300' : 'text-emerald-300'}">${sgn(p.balance_m3)}</td><td class="tabular-nums text-right">${p.n_waybills}</td></tr>`).join('');
    return wrap(header('<span class="text-slate-500">3 ·</span> Transport & supply <span class="tag real align-middle ml-2">LoadProof</span>', 'Every plot is a bank account funded by the satellite. Every waybill withdraws from it. Kinéis load tags witness each truck.') +
      `<div class="card overflow-x-auto"><table class="tbl"><thead><tr><th>Plot</th><th>Verdict</th><th class="text-right">Satellite deposit m³</th><th class="text-right">Claimed m³</th><th class="text-right">Balance m³</th><th class="text-right">Loads</th></tr></thead><tbody>${rows}</tbody></table></div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Supply-chain alerts</h2>${feedHTML('transport')}</div>`);
  },
  market() {
    const wb = D.waybills.filter(w => w.flags.length).slice(0, 14);
    return wrap(header('<span class="text-slate-500">4 ·</span> Market & compliance', 'Buyers get proof of origin per load and an EUDR-shaped evidence bundle per plot. EUDR applies from 30 Dec 2026.') +
      `<div class="grid lg:grid-cols-[1fr_1.4fr] gap-4">${legalCard()}
        <div class="card p-4 overflow-x-auto"><div class="section-title mb-2">Flagged incoming loads (synthetic waybills)</div><table class="tbl"><thead><tr><th>Waybill</th><th>Plot</th><th>Date</th><th class="text-right">m³</th><th>Why</th></tr></thead><tbody>
        ${wb.map(w => `<tr><td class="font-mono text-[12px] text-white">${w.waybill}</td><td>${w.plot}</td><td class="tabular-nums">${w.date}</td><td class="text-right tabular-nums">${w.m3}</td><td class="text-slate-400">${esc(w.flags.join(', '))}</td></tr>`).join('')}</tbody></table></div></div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Market alerts</h2>${feedHTML('market')}</div>`);
  },
  replant() {
    return wrap(header('<span class="text-slate-500">5 ·</span> Replanting', 'Close the loop: prove the forest grows back. NDVI regrowth tracking per cut plot.') +
      `<div class="grid lg:grid-cols-[1.4fr_1fr] gap-4">${regrowthCard(false)}${roadmapCard()}</div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Replanting alerts</h2>${feedHTML('replant')}</div>`);
  },
  authority() {
    const cases = D.peru.filter(c => c.images && c.images.before);
    return wrap(header('Authority view <span class="tag align-middle ml-2">B2G</span>', 'For inspectors and customs: the same engine flags laundering patterns. Real, officially sanctioned cases from Peru (OSINFOR). Leads for inspectors, not proof.') +
      `<div class="grid md:grid-cols-3 gap-4">${cases.map(c => `<div class="card overflow-hidden cursor-pointer hover:border-white/15" data-case="${c.id}">
        <div class="grid grid-cols-2 gap-px bg-black"><img src="${c.images.before}" class="w-full h-36 object-cover"><img src="${c.images.after}" class="w-full h-36 object-cover"></div>
        <div class="p-4"><div class="flex items-center gap-2">${sevChip(c.id.includes('control') ? 'ok' : 'critical')}<span class="tag">${esc((c.official_status || '').split('(')[0])}</span></div>
        <div class="text-white font-semibold mt-2 text-[14.5px] leading-snug">${esc(sentence(c.verdict).replace(' - ', ': '))}</div><div class="text-[12.5px] text-slate-400 mt-1">${esc(c.country)}</div></div></div>`).join('')}</div>
       <div class="card mt-5 p-3"><div id="bigMap" class="h-[380px] rounded-xl"></div></div>
       <div class="mt-5"><h2 class="text-[15px] font-semibold text-white mb-3">Authority alerts</h2>${feedHTML('authority')}</div>`);
  },
  settings() {
    const row = (t, s, on) => `<div class="flex items-center justify-between py-3.5 border-b border-white/5"><div><div class="text-white text-sm font-medium">${t}</div><div class="text-[12.5px] text-slate-500">${s}</div></div><div class="switch ${on ? 'on' : ''}" style="${on ? 'background:#16a34a' : ''}"></div></div>`;
    return wrap(header('Settings', 'Notification routing and data sources (demo, not wired).') + `<div class="card p-5 max-w-2xl">
      ${row('Critical alerts → SMS + e-mail', 'Inspectors and the procurement lead', true)}${row('Kinéis load tags', 'Satellite IoT messages from load tags and ground sensors', true)}
      ${row('Weather-station fallback', 'Use the nearest station where there is no IoT sensor', true)}${row('Thermal satellites', 'Landsat thermal now, TRISHNA when it launches', false)}
      ${row('Daily EUDR evidence export', 'One bundle per plot, demo format', false)}</div>`);
  },
};
function verdictPill(v) { const s = { RED: 'critical', YELLOW: 'warning', GREEN: 'ok' }[v]; return `<span class="sev ${s}"><span class="dot"></span>${v}</span>`; }

// ------------------------------------------------------------------ module cards
function harvestCard(compact) {
  const h = D.lt1.harvest; if (!h) return '';
  const col = { GREEN: '#22c55e', YELLOW: '#f59e0b', RED: '#ef4444' };
  const days = compact ? h.days.filter(d => d.date >= today.date).slice(0, 9) : h.days;
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Harvest window · LT1</div><span class="tag real">Open-Meteo + Sentinel-1</span></div>
    <div class="text-white font-semibold mt-2 ${compact ? 'text-[14px]' : 'text-[17px]'}">${esc(h.recommendation)}</div>
    <div class="flex gap-1 mt-3">${days.map(d => `<div class="hday ${d.today ? 'today' : ''}" style="background:${col[d.status]}${d.date < today.date ? '55' : ''}" title="${d.date}: ${esc(d.reason)}"></div>`).join('')}</div>
    <div class="flex justify-between text-[10.5px] text-slate-500 mt-1.5"><span>${dshort(days[0].date)}</span><span>today</span><span>${dshort(days[days.length - 1].date)}</span></div>
    ${compact ? '' : `<div class="mt-4 text-[13px] text-slate-400">Today: ${esc(today.reason)}.</div>
      <div class="mt-3 text-[12px] text-slate-500 leading-relaxed">Rules: frozen soil or snow above 40 cm = good winter conditions (Harvester Seasons, FI). Thresholds such as −1 °C for 2 days and soil moisture 0.30 / 0.40 are our assumptions, editable per customer. Source: ${esc(h.source)}.</div>`}</div>`;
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
function regrowthCard(compact) {
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Regrowth · LT1</div><span class="tag real">Sentinel-2 NDVI</span></div>
    <div class="flex items-baseline gap-2 mt-2"><div class="text-[26px] font-bold text-white tabular-nums">${ndviLast.ndvi.toFixed(2)}</div><div class="text-[13px] text-slate-400">NDVI now · ${ndviPre ? ndviPre.toFixed(2) : '—'} before the cut</div></div>
    <div class="mt-2">${sparkline(D.lt1.ndvi, 320, compact ? 56 : 120, LT1.cut_seen)}</div>
    <div class="flex justify-between text-[10.5px] text-slate-500 mt-1"><span>${dshort(D.lt1.ndvi[0].date)}</span><span class="text-red-300">cut ${dshort(LT1.cut_seen)}</span><span>${dshort(ndviLast.date)}</span></div>
    ${compact ? '' : `<div class="mt-3 text-[13px] text-slate-400">Canopy not back yet. Forest OS keeps watching every cut plot and raises "replanting overdue" when NDVI stays low long after the cut (threshold per country rules; demo).</div>`}</div>`;
}
function beetleCard() {
  const b = D.lt1.beetle;
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Bark-beetle watch</div><span class="tag real">Sentinel-2</span></div>
    <div class="mt-3 flex items-center gap-2">${sevChip(b.flag === 'GREEN' ? 'ok' : 'warning')}<span class="text-white font-semibold">LT1 forest ring stable</span></div>
    <div class="text-[13px] text-slate-400 mt-2 leading-relaxed">${esc(b.message)}</div><div class="text-[11.5px] text-slate-500 mt-2">${fmt(b.n_scenes)} Sentinel-2 dates, ${dshort(b.first)} → ${dshort(b.last)}. Thresholds unvalidated; no spruce mask yet.</div></div>`;
}
function fireCard() {
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Fire risk</div><span class="tag demo">demo</span></div>
    <div class="text-white font-semibold mt-3">Thermal satellites + Kinéis ground sensors</div>
    <div class="text-[13px] text-slate-400 mt-2 leading-relaxed">Heat anomalies from Landsat thermal now (TRISHNA later), confirmed by low-cost fire and soil sensors sending over Kinéis satellite IoT, with nearby weather stations as the fallback where there is no sensor.</div>
    <div class="text-[11.5px] text-slate-500 mt-2">No fire readings in this prototype yet.</div></div>`;
}
function ageCard() {
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Stand age & carbon</div><span class="tag demo">demo</span></div>
    <div class="text-white font-semibold mt-3">Harvest mature stands responsibly, then replant</div>
    <div class="text-[13px] text-slate-400 mt-2 leading-relaxed">Mature stands sequester less carbon than young, growing forest. Forest OS will rank stands by age (forest cadastre) and climate stress so harvest plans balance profit, carbon and nature.</div>
    <div class="text-[11.5px] text-slate-500 mt-2">Stand-age layer not connected yet.</div></div>`;
}
function stackCard() {
  const s = [['Optical', 'Sentinel-2 · cuts, NDVI, beetle stress', true], ['Radar', 'Sentinel-1 · dates the cut through clouds, soil frost / wetness', true],
    ['Thermal', 'Landsat thermal now · TRISHNA later · heat & fire', false], ['Satellite IoT', 'Kinéis · load tags, soil & fire sensors anywhere', true], ['Weather', 'Open-Meteo + nearby stations as fallback', true]];
  return `<div class="card p-5"><div class="section-title">Why a complex system</div><div class="text-white font-semibold mt-1">Optical images alone say little. Forest OS fuses five sources.</div>
    <div class="grid sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-4">${s.map(([t, d, live]) => `<div class="rounded-xl border border-white/5 bg-white/[.02] p-3.5"><div class="flex items-center justify-between"><div class="text-white text-[13.5px] font-semibold">${t}</div><span class="tag ${live ? 'real' : 'demo'}">${live ? 'in prototype' : 'roadmap'}</span></div><div class="text-[12px] text-slate-400 mt-1.5 leading-relaxed">${d}</div></div>`).join('')}</div></div>`;
}
function permitCard() {
  return `<div class="card p-4"><div class="flex items-center justify-between"><div class="section-title">Legal base</div><span class="tag demo">integration planned</span></div>
    <ul class="mt-3 space-y-2.5 text-[13px] text-slate-300">
      <li><b class="text-white">LT felling permits</b><div class="text-slate-400">VMT register: permit no., dates, cadastral plot, area, species. Public, updated daily.</div></li>
      <li><b class="text-white">EUDR</b><div class="text-slate-400">Geolocation + due diligence for wood placed on the EU market, from 30 Dec 2026.</div></li>
      <li><b class="text-white">Mismatch = lead, not proof</b><div class="text-slate-400">We compare satellite evidence with the legal record and flag gaps.</div></li></ul></div>`;
}
function legalCard() {
  return `<div class="card p-4"><div class="section-title">EUDR readiness · LT1</div>
    <div class="mt-3 space-y-2 text-[13px]">${[['Geolocation polygon', true], ['Harvest dates (S2 + S1 radar)', true], ['Volume vs satellite capacity', true], ['Tamper-evident evidence chain', true], ['Official TRACES submission', false]].map(([t, ok]) => `<div class="flex items-center gap-2.5"><span class="w-5 h-5 rounded-full grid place-items-center text-[11px] ${ok ? 'bg-emerald-500/15 text-emerald-300' : 'bg-white/5 text-slate-500'}">${ok ? '✓' : '–'}</span><span class="${ok ? 'text-slate-200' : 'text-slate-500'}">${t}</span></div>`).join('')}</div>
    <button class="btn btn-ghost w-full mt-4" data-export="LT1">⬇ Export EUDR evidence bundle <span class="text-slate-500 font-normal">(demo format)</span></button></div>`;
}
function roadmapCard() {
  const r = [['Now', 'Prototype: LT1 real satellite evidence, Kinéis kit sends load events'], ['Q1 2027', 'Winter pilot with a Baltic forest enterprise'], ['2027', 'Baltics → Nordics; thermal + fire sensors'], ['Later', 'Tropical expansion (Peru, Brazil cases already mapped); EU-wide']];
  return `<div class="card p-4"><div class="section-title">Roadmap</div><ol class="mt-3 space-y-3">${r.map(([t, d], i) => `<li class="flex gap-3"><span class="w-2 h-2 rounded-full mt-1.5 ${i ? 'bg-slate-600' : 'bg-emerald-400'}"></span><div><div class="text-white text-[13px] font-semibold">${t}</div><div class="text-[12.5px] text-slate-400">${d}</div></div></li>`).join('')}</ol>
    <div class="mt-4 pt-3 border-t border-white/5 text-[12px] text-slate-500">Responsible business: alerts are leads with sources, never accusations. Every number shows where it came from.</div></div>`;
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

// ------------------------------------------------------------------ detail drawer
function walletChart(p) {
  const max = Math.max(p.deposit_m3, p.withdrawn_m3) || 1;
  const e = p.entries, w = 600, h = 120;
  const bmin = Math.min(0, ...e.map(x => x.balance)), bmax = Math.max(...e.map(x => x.balance), 1);
  const X = i => i / (e.length - 1 || 1) * w, Y = v => h - (v - bmin) / (bmax - bmin) * h;
  const pts = e.map((x, i) => `${X(i).toFixed(1)},${Y(x.balance).toFixed(1)}`).join(' ');
  return `<div class="space-y-2.5">
      <div><div class="flex justify-between text-[12px] mb-1"><span class="text-slate-400">Satellite deposit</span><span class="text-white font-semibold tabular-nums">${fmt(p.deposit_m3)} m³</span></div>
        <div class="h-3 rounded-full bg-white/5"><div class="h-3 rounded-full bg-emerald-500" style="width:${p.deposit_m3 / max * 100}%"></div></div></div>
      <div><div class="flex justify-between text-[12px] mb-1"><span class="text-slate-400">Claimed by waybills</span><span class="text-white font-semibold tabular-nums">${fmt(p.withdrawn_m3)} m³</span></div>
        <div class="h-3 rounded-full bg-white/5"><div class="h-3 rounded-full bg-red-500" style="width:${p.withdrawn_m3 / max * 100}%"></div></div></div></div>
    <div class="mt-4 text-[11px] text-slate-500 mb-1">Balance after each entry</div>
    <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" class="w-full" style="height:${h}px">
      <line x1="0" x2="${w}" y1="${Y(0)}" y2="${Y(0)}" stroke="#ef4444" stroke-opacity=".5" stroke-dasharray="4 4"/>
      <polyline points="${pts}" fill="none" stroke="#e2e8f0" stroke-width="1.8"/>
      <circle cx="${X(e.length - 1)}" cy="${Y(e[e.length - 1].balance)}" r="4" fill="#ef4444"/></svg>`;
}
function evidenceBlock(p, a) {
  const imgs = p.id === 'LT1' ? D.lt1.images : null;
  const r = D.lt1.radar;
  const wb = a.waybill ? D.waybills.find(w => w.waybill === a.waybill) : null;
  const entry = a.waybill ? p.entries.find(e => e.waybill === a.waybill) : null;
  return `
    ${wb ? `<div class="card p-4 mb-4"><div class="section-title mb-3">This load</div><div class="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[13px]">
        ${[['Waybill', wb.waybill], ['Date', dshort(wb.date)], ['Volume', wb.m3 + ' m³ ' + wb.species], ['Truck', wb.truck]].map(([k, v]) => `<div><div class="text-slate-500 text-[11.5px]">${k}</div><div class="text-white font-medium mt-0.5">${esc(v)}</div></div>`).join('')}</div>
        <div class="mt-3 text-[13px] text-slate-300">Buyer: ${esc(wb.buyer)}</div>
        ${entry && entry.note ? `<div class="mt-3 rounded-lg bg-red-500/10 border border-red-500/25 px-3 py-2 text-[13px] text-red-200">${esc(entry.note)}</div>` : ''}</div>` : ''}
    ${imgs ? `<div class="grid sm:grid-cols-[1fr_1fr] gap-4 items-start">
      <div><div class="ba" id="ba" style="--x:50%"><img src="${imgs.before}" alt="before"><img class="after" src="${imgs.after}" alt="after"><div class="handle"></div>
        <span class="lbl" style="left:10px">BEFORE · SEP 2025</span><span class="lbl" style="right:10px">AFTER · SEP 2026</span><input type="range" min="0" max="100" value="50" id="baRange" aria-label="Before / after"></div>
        <div class="text-[11px] text-slate-500 mt-1.5">Contains modified Copernicus Sentinel-2 data. Drag to compare.</div></div>
      <div class="space-y-3">
        <div class="card p-3.5"><div class="text-[11.5px] text-slate-500">Area cut</div><div class="text-[26px] font-bold text-white">${p.cut_ha} ha</div><div class="text-[12px] text-slate-400">of a ${p.area_ha} ha plot · ${D.lt1.n_clear_scenes} clear Sentinel-2 scenes</div></div>
        <div class="card p-3.5"><div class="text-[11.5px] text-slate-500">Cut dated by radar</div><div class="text-[20px] font-bold text-white">${dshort(r.last_radar_before).replace(' 2025', '')} – ${dshort(r.first_radar_after)}</div><div class="text-[12px] text-slate-400">Sentinel-1 VH drop ${r.vh_drop_db} dB vs forest ring · ${r.n_scenes} scenes</div></div>
        <div class="card p-3.5"><div class="text-[11.5px] text-slate-500">Most wood this cut can yield</div><div class="text-[20px] font-bold text-white">${fmt(p.deposit_m3)} m³</div><div class="text-[12px] text-slate-400">${p.cut_ha} ha × 350 m³/ha (generous upper bound)</div></div>
      </div></div>` : `<div class="card p-4 text-[13px] text-slate-400">${p.real_satellite ? '' : 'Synthetic demo plot: satellite values are made up to show each rule.'} ${esc(p.reasons.join(' '))}</div>`}
    <div class="grid sm:grid-cols-[1.25fr_1fr] gap-4 mt-4">
      <div class="card p-4"><div class="flex items-center justify-between mb-3"><div class="section-title">Wood wallet</div><div class="text-[24px] font-extrabold tabular-nums ${p.balance_m3 < 0 ? 'text-red-400' : 'text-emerald-300'}">${sgn(p.balance_m3)} m³</div></div>${walletChart(p)}</div>
      <div class="card p-4 flex flex-col"><div class="section-title">Evidence chain</div>
        <div class="mt-3"><span id="chainBadge" class="chain-badge ${p.anchor_ok === false ? 'bad' : 'ok'}">${p.anchor_ok === false ? '❌ BROKEN' : '✅ INTACT'}</span></div>
        <div id="chainMsg" class="text-[12.5px] text-slate-400 mt-2.5 leading-relaxed">${p.n_waybills + 1} entries, each SHA-256-linked to the one before. Re-checked in your browser.</div>
        <label class="flex items-center gap-3 mt-4 cursor-pointer select-none"><div class="switch" id="tamper"></div><span class="text-[13px] text-slate-200">Tamper with a waybill <span class="text-slate-500">(−10 m³ on entry #5)</span></span></label>
        <div class="hash mt-auto pt-4 truncate">head ${p.chain_head.slice(0, 24)}…</div></div>
    </div>
    <div class="text-[11.5px] text-slate-500 mt-3">${p.real_satellite ? 'Satellite evidence is real; the waybills are synthetic (a fictional laundering scenario, not real companies).' : 'Synthetic demo plot and waybills.'}</div>`;
}
function detailHTML(a) {
  const m = MOD[a.module];
  let body = '';
  if (['lt1', 'plot'].includes(a.kind)) body = evidenceBlock(P[a.plot], a);
  else if (a.kind === 'harvest') body = harvestCard(false) + `<div class="mt-4">${stackCard()}</div>`;
  else if (a.kind === 'regrowth' || a.kind === 'replantdemo') body = regrowthCard(false);
  else if (a.kind === 'beetle') body = beetleCard();
  else if (a.kind === 'fire') body = fireCard() + `<div class="mt-4">${stackCard()}</div>`;
  else if (a.kind === 'age') body = ageCard();
  else if (a.kind === 'permit') body = permitCard();
  else if (a.kind === 'kineis') body = `<div class="card p-4"><div class="section-title mb-3">Kinéis message</div><div class="grid grid-cols-2 gap-3 text-[13px]">
      ${Object.entries(a.row).filter(([k, v]) => v && v !== 'None').map(([k, v]) => `<div><div class="text-slate-500 text-[11.5px]">${k}</div><div class="text-white mt-0.5 break-words">${esc(v)}</div></div>`).join('')}</div>
      <div class="text-[12px] text-slate-500 mt-4">Demo traffic decoded by our real codec (23-byte signed load event). The prototype kit <b class="text-slate-300">sends</b> via Kinéis satellite IoT; end-to-end reception is not shown here.</div></div>`;
  else if (a.kind === 'peru') {
    const c = peru[a.caseId]; const mv = c.moved_without_authorisation_m3 || {};
    body = `<div class="grid grid-cols-2 gap-2 rounded-xl overflow-hidden">${c.images.before ? `<img src="${c.images.before}" class="w-full aspect-square object-cover rounded-lg">` : ''}${c.images.after ? `<img src="${c.images.after}" class="w-full aspect-square object-cover rounded-lg">` : ''}</div>
      <div class="card p-4 mt-4 text-[13px] text-slate-300 leading-relaxed"><div class="section-title mb-2">Satellite reading</div>${esc(c.satellite_reading)}</div>
      <div class="card p-4 mt-4 text-[13px]"><div class="section-title mb-2">Official record</div><div class="text-white">${esc(c.official_status)}</div><div class="text-slate-400 mt-1">Permit ${esc(c.permit_title || '')} ${c.holder ? '· ' + esc(c.holder) : ''}</div>${c.field_supervision ? `<div class="text-slate-400 mt-1">Field supervision ${esc(c.field_supervision)}</div>` : ''}
      ${Object.keys(mv).length ? `<table class="tbl mt-3"><tbody>${Object.entries(mv).map(([k, v]) => `<tr><td class="${k === 'total' ? 'text-white font-semibold' : 'text-slate-400'}">${k === 'total' ? 'Total moved without authorisation' : esc(k)}</td><td class="text-right tabular-nums ${k === 'total' ? 'text-white font-semibold' : ''}">${fmt(v, 1)} m³</td></tr>`).join('')}</tbody></table>` : ''}</div>
      <div class="text-[11.5px] text-slate-500 mt-3">Real case, public OSINFOR data. A lead for inspectors, not proof.</div>`;
  }
  const actions = a.module === 'authority' ? ['Open case file', 'Share with customs'] : ['Escalate to inspector', 'Mark reviewed'];
  return `<div class="sticky top-0 z-10 bg-ink-900/95 backdrop-blur border-b border-white/5 px-5 lg:px-6 py-4">
      <div class="flex items-center gap-2 flex-wrap">${sevChip(a.sev)}<span class="tag module">${m.step ? m.step + ' · ' : ''}${m.name}</span>${a.demo ? '<span class="tag demo">demo</span>' : ''}${a.synthetic ? '<span class="tag">synthetic</span>' : ''}
        <button id="closeDrawer" class="ml-auto p-1.5 rounded-lg hover:bg-white/5 text-slate-400" aria-label="Close"><svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>
      <h2 class="text-[19px] font-bold text-white mt-2.5 leading-snug">${esc(a.title)}</h2>
      <div class="text-[13px] text-slate-400 mt-1">${esc(a.sub)}</div>
      <div class="flex gap-1.5 mt-2.5 flex-wrap">${a.sources.map(s => `<span class="tag">${s}</span>`).join('')}${a.time ? `<span class="tag">${dshort(a.time)}</span>` : ''}</div></div>
    <div class="px-5 lg:px-6 py-5">${body}
      ${a.plot && P[a.plot] ? `<div class="card p-3 mt-4"><div id="detailMap" class="h-56 rounded-xl"></div></div>` : ''}
      <div class="flex flex-wrap gap-2.5 mt-5 pb-6">
        <button class="btn btn-danger" data-act="${actions[0]}">${actions[0]}</button>
        <button class="btn btn-ghost" data-act="${actions[1]}">${actions[1]}</button>
        ${a.plot && P[a.plot] ? `<button class="btn btn-ghost" data-export="${a.plot}">⬇ Export EUDR evidence bundle <span class="text-slate-500 font-normal">(demo format)</span></button>` : ''}
      </div></div>`;
}
function openAlert(id, push = true) {
  const a = A.find(x => x.id === id); if (!a) return;
  if (!arrived.includes(id)) { arrived.unshift(id); const qi = queue.indexOf(id); if (qi >= 0) queue.splice(qi, 1); }
  current.alert = id;
  const dr = $('#drawer'); dr.innerHTML = detailHTML(a); dr.scrollTop = 0;
  dr.classList.remove('translate-x-full'); $('#overlay').classList.remove('hidden');
  if (push && location.hash !== '#alert/' + id) history.pushState(null, '', '#alert/' + id);
  document.querySelectorAll('.alert').forEach(el => el.classList.toggle('selected', el.dataset.alert === id));
  const r = $('#baRange'); if (r) r.addEventListener('input', e => $('#ba').style.setProperty('--x', e.target.value + '%'));
  const t = $('#tamper'); if (t) t.addEventListener('click', async () => {
    t.classList.toggle('on'); const p = P[a.plot];
    const bad = await verifyChain(p.entries, t.classList.contains('on') ? Math.min(5, p.entries.length - 1) : -1);
    const b = $('#chainBadge');
    b.className = 'chain-badge ' + (bad === null ? 'ok' : 'bad'); b.textContent = bad === null ? '✅ INTACT' : '❌ BROKEN';
    $('#chainMsg').innerHTML = bad === null ? `${p.n_waybills + 1} entries, each SHA-256-linked to the one before. Re-checked in your browser.` :
      `<span class="text-red-200">Entry #${bad} (${p.entries[bad].waybill}) no longer matches its hash, so every later entry is invalid too. A changed document is detected.</span>`;
  });
  if (a.plot && P[a.plot]) setTimeout(() => mountMap('detailMap', [a.plot], { maxZoom: 16, pad: 20 }), 320);
}
function closeDrawer(push = true) {
  $('#drawer').classList.add('translate-x-full'); $('#overlay').classList.add('hidden'); current.alert = null;
  document.querySelectorAll('.alert.selected').forEach(el => el.classList.remove('selected'));
  if (push && location.hash.startsWith('#alert/')) history.pushState(null, '', '#' + current.view);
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
  const el = Object.assign(document.createElement('a'), { href: url, download: `forestos_eudr_demo_${id}.geojson` }); el.click();
  toast('EUDR evidence bundle exported (demo format)');
}
function toast(msg) { const t = $('#toast'); t.innerHTML = `<div class="card px-4 py-2.5 text-sm text-white flex items-center gap-2"><span class="text-emerald-300">✓</span>${esc(msg)}</div>`; t.classList.remove('hidden'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.add('hidden'), 2600); }

// ------------------------------------------------------------------ routing
function render() {
  renderNav();
  $('#view').innerHTML = (VIEWS[current.view] || VIEWS.overview)();
  if (current.view === 'overview') mountMap('miniMap', ['LT1', 'A', 'B', 'C', 'D'], { mini: true, maxZoom: 13, pad: 28 });
  if (current.view === 'authority') mountMap('bigMap', [], { peru: true, maxZoom: 6, pad: 60 });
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
document.addEventListener('click', e => {
  const al = e.target.closest('[data-alert]'); if (al) { openAlert(al.dataset.alert); return; }
  const sv = e.target.closest('[data-sev]'); if (sv) { filter.sev = sv.dataset.sev; render(); return; }
  const ex = e.target.closest('[data-export]'); if (ex) { exportBundle(ex.dataset.export); return; }
  const ac = e.target.closest('[data-act]'); if (ac) { toast(`${ac.dataset.act}: done (demo)`); return; }
  const pl = e.target.closest('[data-plot]'); if (pl) { const a = A.find(x => x.plot === pl.dataset.plot && ['lt1', 'plot'].includes(x.kind)); if (a) openAlert(a.id); return; }
  const cs = e.target.closest('[data-case]'); if (cs) { const a = A.find(x => x.caseId === cs.dataset.case); if (a) openAlert(a.id); return; }
  if (e.target.closest('#closeDrawer') || e.target.id === 'overlay') { closeDrawer(); return; }
  if (e.target.closest('#menuBtn')) { $('#mnav').classList.remove('hidden'); return; }
  if (e.target.closest('[data-close]')) $('#mnav').classList.add('hidden');
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); if (e.key === '/' && document.activeElement !== $('#search')) { e.preventDefault(); $('#search').focus(); } });
$('#search').addEventListener('input', e => { filter.q = e.target.value; const f = document.getElementById('feed'); if (f) { const v = current.view; render(); const s = $('#search'); s.focus(); } });
$('#satStatus').innerHTML = `<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M4 20 20 4M14 4h6v6"/></svg>Sentinel-2 ${dshort(ndviLast.date).replace(' 2026', '')} · Sentinel-1 ${dshort(D.lt1.s1_last).replace(' 2026', '')}`;

// live replay timer
const params = new URLSearchParams(location.search);
const replayMs = params.has('still') ? 0 : 9000;
if (params.has('still')) { queue.splice(0).forEach(id => arrived.unshift(id)); }
function tick() {
  if (!queue.length) return;
  const id = queue.pop(); arrived.unshift(id); fresh.add(id);
  if (!current.alert) { const st = $('#view').scrollTop; render(); $('#view').scrollTop = st; } else renderNav();
  if (queue.length) setTimeout(tick, replayMs);
}
route();
if (replayMs) setTimeout(tick, 4000);
})();
