// Forest OS landing: content + scroll reveals + map. Plain JS, no build step.
(() => {
  const L = window.LANDING, $ = s => document.querySelector(s);
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fmt = n => n.toLocaleString('en-GB');
  const mt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  const dshort = s => new Date(s + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

  // 01 · live packet
  const I = L.iot, minus = v => String(v).replace('-', '\u2212');
  $('#tiles').innerHTML = [['Temperature', minus(I.temp_c), '°C', 'cold'], ['Humidity', I.humidity_pct, '%', ''], ['Pressure', I.pressure_hpa, 'hPa', '']]
    .map(([k, v, u, c]) => `<div class="tile ${c}"><div class="k">${k}</div><div class="v">${v}<small>${u}</small></div></div>`).join('');
  $('#pmeta').textContent = `Device ${I.device_id} · ${I.kit} · received ${dshort(I.received)} · ${I.payload_bytes} bytes`;
  const ic = { s: 'M12 21v-8M12 13c-4 0-7-3-7-8 5 0 7 3 7 8Zm0 0c0-4 2-7 7-7 0 5-3 7-7 7ZM8 21h8', k: 'M7 7l3-3 4 4-3 3-4-4ZM13 13l4 4-3 3-4-4 3-3ZM4 20l3-3M16.5 7.5l3.5-3.5M9 9l6 6',
    g: 'M5 5a10 10 0 0014 14L5 5ZM12 12l5-5M17 4v3h3M4 20h6', a: 'M6 16V11a6 6 0 1112 0v5l2 2H4l2-2ZM10 21a2 2 0 004 0' };
  const svg = d => `<svg fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${d}"/></svg>`;
  $('#miniflow').innerHTML = [['s', 'Sensor'], ['k', 'Kinéis satellite'], ['g', 'Ground station'], ['a', 'Forest OS']]
    .map(([k, t], i) => `<div class="mf"><i>${svg(ic[k])}</i>${t}</div>${i < 3 ? `<div class="mline"><b style="animation-delay:${i}s"></b></div>` : ''}`).join('');

  // 02 · flow map (Eurostat 2024, HS 4403)
  const S = L.stats, N = L.names, M = L.map, C = M.cent;
  $('#flowLead').textContent = `${mt(S.total_t)} million tonnes of roundwood crossed EU borders in 2024. Forest OS shows where it moves, and where a mill would haul the least.`;
  $('#stats').innerHTML = [[`${mt(S.total_t)} Mt`, 'roundwood traded between EU countries, 2024'],
    [`${mt(S.top.t)} Mt`, `biggest single flow: ${N[S.top.from]} → ${N[S.top.to]}`],
    [`${mt(S.top_importer[1])} Mt`, `${N[S.top_importer[0]]} buys the most`]].map(([b, s]) => `<div class="stat"><b>${b}</b><span>${s}</span></div>`).join('');
  $('#fsrc').textContent = `Source: ${L.source} Top ${L.flows.length} of ${S.n_flows} flows shown. The least-haul point is a simple model (weighted geometric median of where this wood is shipped from and to), not a business case.`;
  const map = $('#map'); map.setAttribute('viewBox', `0 0 ${M.w} ${M.h}`);
  const maxT = L.flows[0].t, eu = new Set(M.eu);
  const arcs = L.flows.map((f, i) => {
    const [x1, y1] = C[f.from], [x2, y2] = C[f.to], dx = x2 - x1, dy = y2 - y1, d = Math.hypot(dx, dy);
    const cx = (x1 + x2) / 2 - dy * .28, cy = (y1 + y2) / 2 + dx * .28 - d * .05;
    const len = Math.round(d * 1.25 + 20), w = (1.2 + 6.5 * Math.sqrt(f.t / maxT)).toFixed(1), p = `M${x1},${y1}Q${cx.toFixed(1)},${cy.toFixed(1)} ${x2},${y2}`;
    return `<path class="arc" id="a${i}" d="${p}" stroke-width="${w}" style="--len:${len};--dl:${(i * .09).toFixed(2)}s"><title>${N[f.from]} → ${N[f.to]}: ${fmt(f.t)} t (2024)</title></path>` +
      (RM || i > 9 ? '' : `<circle class="pkt" r="2.4"><animateMotion dur="${(3 + i * .25).toFixed(2)}s" begin="${(1.6 + i * .09).toFixed(2)}s" repeatCount="indefinite" path="${p}"/></circle>`);
  }).join('');
  const nodes = [...new Set(L.flows.flatMap(f => [f.from, f.to]))];
  const B = S.best;
  map.innerHTML = `<defs><linearGradient id="arcg" x1="0" x2="1"><stop offset="0" stop-color="#0ea5e9"/><stop offset="1" stop-color="#7ef0a6"/></linearGradient></defs>
    ${M.countries.map(c => `<path class="land ${eu.has(c.iso) ? 'eu' : ''}" d="${c.d}"/>`).join('')}
    ${arcs}
    ${nodes.map(k => `<circle class="node" cx="${C[k][0]}" cy="${C[k][1]}" r="3"/>`).join('')}
    ${['AT', 'SE', 'LV', 'FI', 'PT', 'LT', 'BE', 'PL', 'ES'].map(k => `<text class="cname" x="${C[k][0] + 6}" y="${C[k][1] - 6}">${N[k]}</text>`).join('')}
    <g class="best"><circle class="ring" cx="${B.x}" cy="${B.y}" r="9"/><circle cx="${B.x}" cy="${B.y}" r="5" fill="#fcd34d"/>
      <line x1="${B.x}" y1="${B.y}" x2="${B.x - 70}" y2="${B.y + 70}" stroke="#fcd34d" stroke-opacity=".5"/><text x="${B.x - 74}" y="${B.y + 86}" text-anchor="end">Least-haul point</text><text x="${B.x - 74}" y="${B.y + 101}" text-anchor="end" style="font-weight:400;fill:#cbb878">~${B.lon}° E, ${B.lat}° N</text></g>`;

  // reveals
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .18 });
  document.querySelectorAll('.reveal').forEach(el => RM ? el.classList.add('in') : io.observe(el));

  // slider
  document.querySelectorAll('.ba input').forEach(inp => inp.addEventListener('input', () => inp.parentElement.style.setProperty('--x', inp.value + '%')));
})();
