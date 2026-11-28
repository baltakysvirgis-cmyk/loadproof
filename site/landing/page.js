// Forest OS landing: content, maps, case switcher and scroll reveals. Plain JS, no build step.
(() => {
  const L = window.LANDING, $ = s => document.querySelector(s);
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || new URLSearchParams(location.search).get('t') !== null;
  const fmt = n => Math.round(n).toLocaleString('en-GB');
  const mt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  const minus = v => String(v).replace('-', '\u2212');

  // ---------- hero chips: never cover the headline
  function placeChips() {
    const h = $('.hero-copy h1').getBoundingClientRect(), s = $('.hero-copy .sub').getBoundingClientRect(), nav = $('.nav').getBoundingClientRect();
    const safe = { l: Math.min(h.left, s.left) - 24, r: Math.max(h.right, s.right) + 24, t: h.top - 28, b: s.bottom + 24 };
    document.querySelectorAll('.chip').forEach(c => {
      c.style.visibility = 'visible'; const r = c.getBoundingClientRect();
      const hit = !(r.right < safe.l || r.left > safe.r || r.bottom < safe.t || r.top > safe.b) || r.top < nav.bottom + 8;
      c.style.visibility = hit ? 'hidden' : 'visible';
    });
  }
  addEventListener('resize', placeChips); document.fonts && document.fonts.ready.then(placeChips); placeChips();

  // ---------- 01 · real packet + IoT map
  const I = L.iot;
  $('#tiles').innerHTML = [['Temperature', minus(I.temp_c), '°C', 'cold'], ['Humidity', I.humidity_pct, '%'], ['Pressure', I.pressure_hpa, 'hPa'],
    ['Light', I.light, 'dark'], ['Sound', I.sound, 'raw'], ['Potentiometer', I.pot, 'raw']]
    .map(([k, v, u, c]) => `<div class="tile ${c || ''}"><div class="k">${k}</div><div class="v">${v}<small>${u}</small></div></div>`).join('');
  const DEV = [54.8998, 23.9616];                 // Santakos slėnis, K. Baršausko g. 59, Kaunas (OSM Nominatim), approximate
  const LT1 = [54.7313, 23.5751];
  const im = L.map ? window.L : null;
  const mapEl = $('#iotmap');
  if (window.L && mapEl) {
    const m = window.L.map(mapEl, { zoomControl: false, attributionControl: true, scrollWheelZoom: false, dragging: !matchMedia('(pointer: coarse)').matches });
    window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', { maxZoom: 16,
      attribution: 'Tiles © Esri, HERE, Garmin, © OpenStreetMap contributors' }).addTo(m);
    m.fitBounds([[54.5, 23.15], [55.15, 24.6]], { padding: [10, 10] });
    // demo sensor grid in the Kazlų Rūda forest around LT1
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
      const p = [54.68 + i * .032 + (j % 2) * .008, 23.43 + j * .062];
      window.L.circleMarker(p, { radius: 3.5, color: '#7ef0a6', weight: 1, fillColor: '#7ef0a6', fillOpacity: .35, opacity: .6 }).addTo(m);
    }
    window.L.circleMarker(LT1, { radius: 6, color: '#ef4444', weight: 2, fillColor: '#ef4444', fillOpacity: .5 }).bindTooltip('Kazlų Rūda · 2.83 ha cut').addTo(m);
    const dev = window.L.marker(DEV, { icon: window.L.divIcon({ className: '', html: '<div class="devpin"><span></span></div>', iconSize: [0, 0] }) }).addTo(m);
    dev.bindTooltip('Our kit · Kaunas', { permanent: true, direction: 'top', offset: [0, -14], className: 'devtip' });
    // illustrative satellite pass, roughly along a near-polar ground track (NNE -> SSW)
    const sat = window.L.marker([0, 0], { icon: window.L.divIcon({ className: '', html: '<div class="satpin"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7l3-3 4 4-3 3-4-4ZM13 13l4 4-3 3-4-4 3-3ZM4 20l3-3M16.5 7.5l3.5-3.5M9 9l6 6"/></svg></div>', iconSize: [0, 0] }) }).addTo(m);
    const A = [55.35, 24.55], B = [54.45, 23.35];
    window.L.polyline([A, B], { color: '#7fe3f0', weight: 1, opacity: .35, dashArray: '4 6' }).addTo(m);
    const beam = $('#beam');
    const step = now => {
      const f = RM ? .45 : ((now / 1000) % 9) / 9, p = [A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f];
      sat.setLatLng(p);
      const a = m.latLngToContainerPoint(DEV), b = m.latLngToContainerPoint(p), W = mapEl.clientWidth, H = mapEl.clientHeight;
      beam.setAttribute('viewBox', `0 0 ${W} ${H}`);
      beam.innerHTML = `<defs><linearGradient id="bg" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#7ef0a6"/><stop offset="1" stop-color="#7fe3f0"/></linearGradient></defs>
        <line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="url(#bg)" stroke-width="1.5" stroke-dasharray="3 7" class="beamline"/>`;
      if (!RM) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    new ResizeObserver(() => m.invalidateSize()).observe(mapEl);
  }

  // ---------- 02 · flow map (Eurostat 2024, HS 4403) on OSRM road paths / Baltic sea legs
  const S = L.stats, N = L.names, M = L.map, C = M.cent;
  $('#flowLead').textContent = `${mt(S.total_t)} million tonnes of roundwood crossed EU borders in 2024. Lithuania shipped ${mt(L.lt.exports_t)} Mt of it. Forest OS shows where it moves, and where a mill would haul the least.`;
  $('#stats').innerHTML = [[`${mt(S.total_t)} Mt`, 'roundwood traded between EU countries, 2024'],
    [`${mt(L.lt.exports_t)} Mt`, 'shipped from Lithuania, mostly to Latvia and Poland'],
    [`${mt(S.top.t)} Mt`, `biggest single flow: ${N[S.top.from]} → ${N[S.top.to]}`]].map(([b, s]) => `<div class="stat"><b>${b}</b><span>${s}</span></div>`).join('');
  $('#fsrc').textContent = `Eurostat Comext 2024, roundwood (HS 4403), intra-EU. Road paths from OSRM; Baltic crossings drawn by sea.`;
  const map = $('#map'); map.setAttribute('viewBox', `0 0 ${M.w} ${M.h}`);
  const maxT = L.flows[0].t, eu = new Set(M.eu);
  const arcs = L.flows.map((f, i) => {
    const w = (1 + 6 * Math.sqrt(f.t / maxT)).toFixed(1), id = `r${i}`;
    return `<path class="arc ${f.lt ? 'lt' : ''} ${f.mode}" id="${id}" d="${f.d}" pathLength="1000" stroke-width="${w}" style="--dl:${(i * .07).toFixed(2)}s"><title>${N[f.from]} → ${N[f.to]}: ${fmt(f.t)} t in 2024 (${f.mode === 'sea' ? 'by sea' : 'road'})</title></path>` +
      (RM || (!f.lt && i > 10) ? '' : `<circle class="pkt ${f.lt ? 'lt' : ''}" r="${f.lt ? 2.6 : 2.2}"><animateMotion dur="${(5 + (i % 5) * .7).toFixed(1)}s" begin="${(1.8 + i * .07).toFixed(2)}s" repeatCount="indefinite"><mpath href="#${id}"/></animateMotion></circle>`);
  }).join('');
  const nodes = [...new Set(L.flows.flatMap(f => [f.from, f.to]))];
  const B = S.best, P = L.lt1.pt;
  map.innerHTML = `${M.countries.map(c => `<path class="land ${eu.has(c.iso) ? 'eu' : ''} ${c.iso === 'LT' ? 'ltc' : ''}" d="${c.d}"/>`).join('')}
    ${arcs}
    ${L.lt1.routes.map(r => `<path class="lt1r" d="${r.d}"/>`).join('')}
    ${nodes.map(k => `<circle class="node ${k === 'LT' ? 'lt' : ''}" cx="${C[k][0]}" cy="${C[k][1]}" r="${k === 'LT' ? 4 : 3}"/>`).join('')}
    ${['AT', 'SE', 'LV', 'FI', 'PT', 'BE', 'PL', 'ES', 'CZ', 'DE'].map(k => `<text class="cname" x="${C[k][0] + 6}" y="${C[k][1] - 6}">${N[k]}</text>`).join('')}
    <g class="lt1"><circle cx="${P[0]}" cy="${P[1]}" r="4.5"/><text x="${P[0] - 8}" y="${P[1] + 16}" text-anchor="end">LT1 Kazlų Rūda</text></g>
    <g class="best"><circle class="ring" cx="${B.x}" cy="${B.y}" r="9"/><circle cx="${B.x}" cy="${B.y}" r="5" fill="#fcd34d"/>
      <line x1="${B.x}" y1="${B.y}" x2="${B.x - 70}" y2="${B.y + 70}" stroke="#fcd34d" stroke-opacity=".5"/><text x="${B.x - 74}" y="${B.y + 86}" text-anchor="end">Least-haul point</text><text x="${B.x - 74}" y="${B.y + 101}" text-anchor="end" style="font-weight:400;fill:#cbb878">~${B.lon}° E, ${B.lat}° N</text></g>`;

  // ---------- 03 · before/after case switcher (real imagery only)
  const CASES = [
    { id: 'lt1', tab: 'Kazlų Rūda', thumb: 'assets/lt1_after.png', b: 'assets/lt1_before.png', a: 'assets/lt1_after.png', pix: true,
      bl: '9 Sep 2025', al: '30 Sep 2026', badge: 'RED', vt: 'Paper says 2,144 m³. Space says 990.',
      vs: 'The waybills overdraw this plot by 1,153 m³.',
      copy: 'Sentinel-2 saw 2.83 ha go at Kazlų Rūda, and radar dates the cut to 18–21 December. We check the paperwork against what the forest could actually give.',
      src: 'Sentinel-2, 9 Sep 2025 / 30 Sep 2026 · 10 m pixels, about 400 m across' },
    { id: 'lt1w', sq: true, tab: 'Kazlų Rūda, 4 km', thumb: 'assets/lt1_wide_after.jpg', b: 'assets/lt1_wide_before.jpg', a: 'assets/lt1_wide_after.jpg',
      bl: '7 Sep 2025', al: '29 Jun 2026', badge: 'RED', vt: 'One cut in a working forest.',
      vs: 'LT1 in cyan, among the other fresh clearings around it.',
      copy: 'Pull back to 4 km and every new clearing stands out. Each one gets checked against its permit.',
      src: 'Sentinel-2, 7 Sep 2025 / 29 Jun 2026 · 4 × 4 km' },
    { id: 'ata', tab: 'Atahualpa, Peru', thumb: 'assets/atahualpa_after.jpg', b: 'assets/atahualpa_before.jpg', a: 'assets/atahualpa_after.jpg',
      bl: '23 Jul 2017', al: '26 Sep 2019', badge: 'RED', vt: 'Papers say harvested. The forest is still there.',
      vs: 'Permit revoked by OSINFOR. 1,884 m³ moved without authorisation.',
      copy: 'In Loreto, Peru, a permit claimed logging that the satellite never saw. So the wood came from somewhere else.',
      src: 'Sentinel-2, 23 Jul 2017 / 26 Sep 2019 · OSINFOR, permit 16-LOR-SL/PER-FMC-2016-003' },
    { id: 'vq', tab: 'Arco Iris, Peru', thumb: 'assets/vq_after.jpg', b: 'assets/vq_before.jpg', a: 'assets/vq_after.jpg',
      bl: '12 Sep 2015', al: '1 Aug 2017', badge: 'RED', vt: 'Papers say harvested. No logging seen.',
      vs: 'Sanctioned by OSINFOR. 744 m³ moved without authorisation.',
      copy: 'Another Loreto permit: OSINFOR inspectors found the declared trees still standing, and the satellite agrees.',
      src: 'Landsat 8, 12 Sep 2015 / 1 Aug 2017 · OSINFOR, permit 16-MAY/C-D-009-14' },
    { id: 'ctl', tab: 'Ucayali, Peru', thumb: 'assets/control_after.jpg', b: 'assets/control_before.jpg', a: 'assets/control_after.jpg',
      bl: '12 Sep 2023', al: '11 Sep 2024', badge: 'OK', vt: 'Papers say harvested. Space agrees.',
      vs: 'OSINFOR found the volumes justified. This is what honest looks like.',
      copy: 'In Ucayali the permit says logging and the satellite shows logging. Nothing to flag.',
      src: 'Sentinel-2, 12 Sep 2023 / 11 Sep 2024 · OSINFOR, permit 25-PUC/C-DE-CPC/002-12' },
  ];
  $('#cases').innerHTML = CASES.map((c, i) => `<button class="case ${i ? '' : 'on'}" role="tab" data-case="${c.id}"><img src="${c.thumb}" alt=""><span>${c.tab}</span></button>`).join('');
  const show = id => {
    const c = CASES.find(x => x.id === id);
    document.querySelectorAll('.case').forEach(b => b.classList.toggle('on', b.dataset.case === id));
    const ba = $('#ba'); ba.classList.toggle('pix', !!c.pix); ba.classList.toggle('sqr', !!c.sq); ba.classList.add('swap');
    setTimeout(() => { $('#baB').src = c.b; $('#baA').src = c.a; $('#baB').alt = c.bl; $('#baA').alt = c.al; ba.classList.remove('swap'); }, RM ? 0 : 180);
    $('#blB').textContent = c.bl; $('#blA').textContent = c.al;
    $('#vb').textContent = ''; $('#vb').className = 'vbadge ' + (c.badge === 'OK' ? 'ok' : '');
    $('#vt').textContent = c.vt; $('#vs').textContent = c.vs; $('#pcopy').textContent = c.copy; $('#psrc').textContent = c.src;
  };
  $('#cases').addEventListener('click', e => { const b = e.target.closest('.case'); if (b) show(b.dataset.case); });
  show('lt1');

  // ---------- reveals + slider
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .15 });
  document.querySelectorAll('.reveal').forEach(el => RM ? el.classList.add('in') : io.observe(el));
  document.querySelectorAll('.ba input').forEach(inp => inp.addEventListener('input', () => inp.parentElement.style.setProperty('--x', inp.value + '%')));
})();
