// Forest OS landing: content, maps, case switcher and scroll reveals. Plain JS, no build step.
(() => {
  const L = window.LANDING, $ = s => document.querySelector(s);
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || new URLSearchParams(location.search).get('t') !== null;
  const fmt = n => Math.round(n).toLocaleString('en-GB');
  const mt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  const minus = v => String(v).replace('-', '\u2212');

  // ---------- hero chips: never cover the headline
  function placeChips() {
    document.querySelectorAll('.chip').forEach(c => { c.style.visibility = 'visible'; });
  }
  addEventListener('resize', placeChips); document.fonts && document.fonts.ready.then(placeChips); placeChips();

  // ---------- 01 · real packet + IoT map
  const I = L.iot;
  $('#tiles').innerHTML = [['Temperature', minus(I.temp_c), '°C', 'cold'], ['Humidity', I.humidity_pct, '%'], ['Pressure', I.pressure_hpa, 'hPa']]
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

  // Planned sensor network: points sit in real forest (Hansen GFC treecover2000 ≥ 30 %), nationwide with a denser cluster near LT1.
  const netEl = $('#netmap');
  if (window.L && netEl && window.SENSORS) {
    const nm = window.L.map(netEl, { zoomControl: false, attributionControl: true, scrollWheelZoom: false, dragging: !matchMedia('(pointer: coarse)').matches });
    window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', { maxZoom: 12,
      attribution: 'Tiles © Esri · forest mask: Hansen GFC treecover2000' }).addTo(nm);
    nm.fitBounds([[53.88, 21.05], [56.45, 26.85]], { padding: [12, 12] });
    (window.SENSORS.points || []).forEach(s => {
      window.L.circleMarker([s[0], s[1]], { radius: s[2] === 'cluster' ? 4.5 : 4, color: '#7ef0a6', weight: 1, fillColor: '#7ef0a6', fillOpacity: s[2] === 'cluster' ? .85 : .55, opacity: .9 }).addTo(nm);
    });
    window.L.circleMarker(LT1, { radius: 6, color: '#ef4444', weight: 2, fillColor: '#ef4444', fillOpacity: .55 }).bindTooltip('LT1 Kazlų Rūda').addTo(nm);
    new ResizeObserver(() => nm.invalidateSize()).observe(netEl);
  }

  // ---------- 02 · Europe timber map
  const E = window.EUROPE;
  const S = L.stats, N0 = L.names, M = L.map, C0 = M.cent;
  const useE = E && E.flows && E.flows.length;
  const fmtMt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  if (useE) {
    const N = E.names, C = E.cent;
    $('#flowLead').textContent = `${fmtMt(S.total_t)} million tonnes of roundwood crossed borders inside the EU in 2024. This map also follows sawnwood and wood chips, and trade with Norway, Britain, Switzerland, Ukraine and the western Balkans. Every line is a flow of at least 100,000 tonnes.`;
    const howto = $('#howto');
    if (howto) howto.innerHTML = `<h3>How to read this</h3>
      <p>Line thickness is tonnes traded in 2024, as reported by the importing country (Eurostat Comext DS-045409). We draw every flow of at least 100,000 tonnes in roundwood (HS 4403), sawnwood (HS 4407) and fuelwood or chips (HS 4401) — ${E.n_drawn} flows among ${Object.keys(E.cent).length} European countries. Use the buttons to view one product at a time. Paths follow real roads (OSRM on OpenStreetMap); sea legs are drawn crossings. The gold point is the shortest-haul location for these flows, a simple calculation. The yellow lines from LT1 are example routes to Kaunas (37 km) and Klaipėda (249 km).</p>`;
    const top = E.flows.slice().sort((a,b)=>b.t-a.t)[0];
    $('#stats').innerHTML = [
      [`${fmtMt(S.total_t)} Mt`, 'roundwood traded between EU countries, 2024'],
      [`${fmtMt(E.drawn_t)} Mt`, 'drawn here: every European flow of 100,000 tonnes or more, three products'],
      [`${fmtMt(top.t)} Mt`, `largest line: ${N[top.from] || top.from} → ${N[top.to] || top.to} (${top.prod})`]
    ].map(([b,s]) => `<div class="stat"><b>${b}</b><span>${s}</span></div>`).join('');
    $('#fsrc').textContent = E.sources.join(' ');
    const prodBox = $('#flowprod');
    const PRODS = [['all','All products'],['roundwood','Roundwood'],['sawnwood','Sawnwood'],['chips','Chips & fuelwood']];
    let prod = 'all';
    const sv = (lon, lat) => {
      const L0 = 10*Math.PI/180, P0 = 52*Math.PI/180, l = lon*Math.PI/180, p = lat*Math.PI/180;
      const k = Math.sqrt(2 / (1 + Math.sin(P0)*Math.sin(p) + Math.cos(P0)*Math.cos(p)*Math.cos(l-L0)));
      const x = k*Math.cos(p)*Math.sin(l-L0), y = k*(Math.cos(P0)*Math.sin(p) - Math.sin(P0)*Math.cos(p)*Math.cos(l-L0));
      return [(x+0.42)/(0.48+0.42)*E.w, (0.38-y)/(0.38+0.34)*E.h];
    };
    const drawFlows = () => {
      const list = prod === 'all' ? (() => {
        const m = new Map();
        E.flows.forEach(f => {
          const k = f.from+'-'+f.to;
          const cur = m.get(k);
          if (!cur) m.set(k, { ...f });
          else { cur.t += f.t; if (f.t > (cur._dom||0)) { cur.prod = f.prod; cur._dom = f.t; } }
        });
        return [...m.values()].sort((a,b)=>b.t-a.t);
      })() : E.flows.filter(f => f.prod === prod).sort((a,b)=>b.t-a.t);
      const maxT = list[0].t;
      const eu = new Set(E.eu);
      const arcs = list.map((f, i) => {
        const w = (0.8 + 5.6 * Math.sqrt(f.t / maxT)).toFixed(1), id = `r${i}`;
        return `<path class="arc ${f.prod} ${f.lt ? 'lt' : ''} ${f.mode}" id="${id}" d="${f.d}" pathLength="1000" stroke-width="${w}" style="--dl:${(i*.03).toFixed(2)}s"><title>${N[f.from]||f.from} → ${N[f.to]||f.to}: ${fmt(f.t)} t of ${f.prod} in 2024</title></path>`;
      }).join('');
      const nodes = [...new Set(list.flatMap(f => [f.from, f.to]))];
      const B = E.best;
      const labels = ['NO','SE','GB','FI','LV','LT','PL','DE','AT','FR','ES','PT','IT','RO','UA','CH','IE','NL','CZ'].filter(k => C[k]);
      let lt1p = '';
      if (E.lt1) {
        const paths = Object.entries(E.lt1).map(([name, r]) => {
          const d = 'M' + r.path.map(([lo,la]) => sv(lo,la).map(x=>x.toFixed(1)).join(',')).join('L');
          return `<path class="lt1r" d="${d}"/>`;
        }).join('');
        const P = sv(23.57517, 54.73131);
        lt1p = `${paths}<g class="lt1"><circle cx="${P[0]}" cy="${P[1]}" r="4.5"/><text x="${P[0]-8}" y="${P[1]+16}" text-anchor="end">LT1 Kazlų Rūda</text></g>`;
      }
      const map = $('#map'); map.setAttribute('viewBox', `0 0 ${E.w} ${E.h}`);
      map.innerHTML = `${E.countries.map(c => `<path class="land ${eu.has(c.iso) ? 'eu' : ''} ${c.iso==='LT'?'ltc':''}" d="${c.d}"/>`).join('')}
        ${arcs}
        ${lt1p}
        ${nodes.map(k => C[k] ? `<circle class="node ${k==='LT'?'lt':''}" cx="${C[k][0]}" cy="${C[k][1]}" r="${k==='LT'?4:3}"/>` : '').join('')}
        ${labels.map(k => `<text class="cname" x="${C[k][0]+6}" y="${C[k][1]-6}">${N[k]}</text>`).join('')}
        <g class="best"><circle class="ring" cx="${B.x}" cy="${B.y}" r="9"/><circle cx="${B.x}" cy="${B.y}" r="5" fill="#fcd34d"/>
          <text x="${B.x-10}" y="${B.y+22}" text-anchor="end">Least-haul point</text>
          <text x="${B.x-10}" y="${B.y+36}" text-anchor="end" style="font-weight:400;fill:#cbb878">~${B.lon}° E, ${B.lat}° N</text></g>`;
    };
    if (prodBox) {
      prodBox.innerHTML = PRODS.map(([id,l]) => `<button type="button" data-prod="${id}" class="${id==='all'?'on':''}">${l}</button>`).join('');
      prodBox.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        prod = b.dataset.prod;
        prodBox.querySelectorAll('button').forEach(x => x.classList.toggle('on', x===b));
        drawFlows();
      });
    }
    drawFlows();
  } else {
    $('#flowLead').textContent = `${mt(S.total_t)} million tonnes of roundwood crossed EU borders in 2024.`;
    $('#stats').innerHTML = '';
  }

  // ---------- 03 · clearance gallery
  const PERU = [
    { id: 'ata', tab: 'Atahualpa, Peru', thumb: 'assets/atahualpa_after.jpg', b: 'assets/atahualpa_before.jpg', a: 'assets/atahualpa_after.jpg',
      bl: '23 Jul 2017', al: '26 Sep 2019', badge: 'RED', vt: 'Papers say harvested. The forest is still there.',
      vs: 'Permit revoked by OSINFOR. 1,884 m³ moved without authorisation.',
      copy: 'This is timber laundering. A permit in Loreto said a volume had been harvested from this forest. The satellite shows the trees still standing, so the wood that travelled on that paperwork came from somewhere else — a forest cut without a permit.',
      src: 'Sentinel-2, 23 Jul 2017 / 26 Sep 2019 · OSINFOR, permit 16-LOR-SL/PER-FMC-2016-003' },
    { id: 'vq', tab: 'Arco Iris, Peru', thumb: 'assets/vq_after.jpg', b: 'assets/vq_before.jpg', a: 'assets/vq_after.jpg',
      bl: '12 Sep 2015', al: '1 Aug 2017', badge: 'RED', vt: 'Papers say harvested. No logging seen.',
      vs: 'Sanctioned by OSINFOR. 744 m³ moved without authorisation.',
      copy: 'Same pattern, a second permit: the paperwork claimed a harvest, inspectors found the trees still standing, and the satellite agrees. The declared volume was laundered from a forest that was never authorised.',
      src: 'Landsat 8, 12 Sep 2015 / 1 Aug 2017 · OSINFOR, permit 16-MAY/C-D-009-14' },
    { id: 'ctl', tab: 'Ucayali, Peru', thumb: 'assets/control_after.jpg', b: 'assets/control_before.jpg', a: 'assets/control_after.jpg',
      bl: '12 Sep 2023', al: '11 Sep 2024', badge: 'OK', vt: 'Papers say harvested. Space agrees.',
      vs: 'OSINFOR found the volumes justified. This is what honest looks like.',
      copy: 'In Ucayali the permit says logging and the satellite shows logging. Nothing to flag.',
      src: 'Sentinel-2, 12 Sep 2023 / 11 Sep 2024 · OSINFOR, permit 25-PUC/C-DE-CPC/002-12' },
  ];
  $('#cases').innerHTML = PERU.map((c, i) => `<button class="case" role="tab" data-case="${c.id}"><img src="${c.thumb}" alt=""><span>${c.tab}</span></button>`).join('');

  const setSlider = (b, a, bl, al, pix, sqr) => {
    const ba = $('#ba');
    ba.classList.toggle('pix', !!pix); ba.classList.toggle('sqr', sqr !== false);
    $('#baB').src = b; $('#baA').src = a; $('#baB').alt = bl; $('#baA').alt = al;
    $('#blB').textContent = bl; $('#blA').textContent = al;
  };
  const drawPolys = (region, selected) => {
    const svg = $('#baPoly'); if (!svg || !region) { if (svg) svg.innerHTML = ''; return; }
    const [w, h] = region.img || [1400, 1400];
    svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    svg.innerHTML = region.clearings.map(c => {
      const d = 'M' + c.ring.map(p => p.join(',')).join('L') + 'Z';
      const on = selected && selected.id === c.id;
      const col = c.lt1 ? '#ff6b6b' : on ? '#fff' : '#00e8e8';
      const sw = c.lt1 || on ? 4 : 2.2;
      return `<path data-id="${c.id}" d="${d}" fill="${on ? 'rgba(255,255,255,.12)' : 'none'}" stroke="${col}" stroke-width="${sw}" vector-effect="non-scaling-stroke"/>`;
    }).join('');
  };

  let cmap, region, selected;
  const CL = window.CLEARINGS;
  const showClearing = (c) => {
    selected = c;
    if (!region) return;
    drawPolys(region, c);
    const ha = c.ha.toFixed(c.ha >= 10 ? 1 : 2);
    $('#vt').textContent = c.lt1 ? `LT1 · ${ha} ha. This is our case.` : `${ha} ha clearing`;
    const hans = c.hansen ? ` Hansen also recorded loss here in ${c.hansen}.` : ' This cut is after the latest Hansen map (loss through 2024).';
    $('#vs').textContent = `Detected by Sentinel-2 NDVI/NBR change.${hans} Permit: not checked.`;
    $('#psrc').textContent = `Sentinel-2, ${fmtDate(region.dates[0])} / ${fmtDate(region.dates[1])} · ${region.width_km} × ${region.width_km} km · ${region.name}`;
    $('#vb').className = 'vbadge';
    document.querySelectorAll('.citem').forEach(el => el.classList.toggle('on', el.dataset.id === c.id));
    if (cmap && c.lat) cmap.setView([c.lat, c.lon], Math.max(cmap.getZoom(), 13), { animate: true });
  };
  const fmtDate = s => {
    const [y,m,d] = s.split('-').map(Number);
    return `${d} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} ${y}`;
  };
  const loadRegion = (id) => {
    if (!CL || !CL.regions) return;
    region = CL.regions.find(r => r.id === id) || CL.regions[0];
    document.querySelectorAll('#regions .case, #regions .region').forEach(b => b.classList.toggle('on', b.dataset.region === region.id));
    setSlider(region.before, region.after, fmtDate(region.dates[0]), fmtDate(region.dates[1]), false, false);
    const [iw, ih] = region.img || [1400,1400];
    $('#ba').style.setProperty('--ar', iw+' / '+ih);
    $('#pcopy').textContent = `${region.n} clearings, ${region.ha} ha, in a ${region.width_km} km view of ${region.name}, ${fmtDate(region.dates[0])} to ${fmtDate(region.dates[1])}.`;
    $('#pgstats').innerHTML = `<b>${region.n}</b> clearings · <b>${region.ha} ha</b> · ${region.name} · ${fmtDate(region.dates[0])} – ${fmtDate(region.dates[1])}`;
    $('#clist').innerHTML = region.clearings.map(c => `<button class="citem" data-id="${c.id}"><span class="cha">${c.ha.toFixed(c.ha>=10?1:2)} ha</span><span>${c.lt1 ? 'LT1 · our case' : (c.hansen ? 'Hansen '+c.hansen : 'new since 2024')}</span></button>`).join('');
    const lt1 = region.clearings.find(c => c.lt1) || region.clearings[0];
    showClearing(lt1);
    // map
    const el = $('#clearmap');
    if (window.L && el) {
      if (cmap) { cmap.remove(); cmap = null; }
      const [w,s,e,n] = region.bbox;
      cmap = window.L.map(el, { zoomControl: false, scrollWheelZoom: false, attributionControl: true });
      window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 17, attribution: 'Tiles © Esri · imagery for context; clearings from Sentinel-2'
      }).addTo(cmap);
      const layers = [];
      region.clearings.forEach(c => {
        const latlngs = c.ll.map(([lo,la]) => [la, lo]);
        const poly = window.L.polygon(latlngs, { color: c.lt1 ? '#ff6b6b' : '#00e8e8', weight: 2, fillOpacity: 0.08 });
        poly.on('click', () => showClearing(c));
        poly.addTo(cmap); layers.push(poly);
      });
      cmap.fitBounds([[s,w],[n,e]], { padding: [16,16] });
      new ResizeObserver(() => cmap && cmap.invalidateSize()).observe(el);
    }
  };
  if (CL && CL.regions && CL.regions.length) {
    $('#regions').innerHTML = CL.regions.map((r,i) => `<button class="region ${i?'':'on'}" data-region="${r.id}">${r.name}</button>`).join('');
    $('#regions').addEventListener('click', e => { const b = e.target.closest('[data-region]'); if (b) loadRegion(b.dataset.region); });
    $('#clist').addEventListener('click', e => { const b = e.target.closest('[data-id]'); if (b && region) { const c = region.clearings.find(x => x.id === b.dataset.id); if (c) showClearing(c); } });
    loadRegion(CL.regions[0].id);
  } else {
    // fallback: the 4 km LT1 slider, until clearings.js is ready
    setSlider('assets/lt1_wide_after.jpg','assets/lt1_wide_after.jpg','7 Sep 2025','29 Jun 2026', false, true);
    $('#baB').src = 'assets/lt1_wide_before.jpg';
  }
  $('#cases').addEventListener('click', e => {
    const b = e.target.closest('.case'); if (!b) return;
    const c = PERU.find(x => x.id === b.dataset.case); if (!c) return;
    document.querySelectorAll('#cases .case').forEach(x => x.classList.toggle('on', x===b));
    setSlider(c.b, c.a, c.bl, c.al, false, true);
    drawPolys(null);
    $('#vt').textContent = c.vt; $('#vs').textContent = c.vs; $('#psrc').textContent = c.src;
    $('#vb').className = 'vbadge ' + (c.badge === 'OK' ? 'ok' : '');
    $('#pcopy').textContent = c.copy;
  });

  // ---------- reveals + slider
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .15 });
  document.querySelectorAll('.reveal').forEach(el => RM ? el.classList.add('in') : io.observe(el));
  document.querySelectorAll('.ba input').forEach(inp => inp.addEventListener('input', () => inp.parentElement.style.setProperty('--x', inp.value + '%')));
})();
