// Forest OS landing: content, maps, clearance tour and scroll reveals. Plain JS, no build step.
(() => {
  const L = window.LANDING, $ = s => document.querySelector(s);
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || new URLSearchParams(location.search).get('t') !== null;
  const fmt = n => Math.round(n).toLocaleString('en-GB');
  const mt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  const minus = v => String(v).replace('-', '\u2212');
  const fmtDate = s => {
    const [y, m, d] = String(s).split('-').map(Number);
    return `${d} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} ${y}`;
  };
  const shortName = r => (r.name || '').split(',')[0].replace(/ forest$/i, '');

  function placeChips() {
    document.querySelectorAll('.chip').forEach(c => { c.style.visibility = 'visible'; });
  }
  addEventListener('resize', placeChips); document.fonts && document.fonts.ready.then(placeChips); placeChips();

  // ---------- 01 · real packet + IoT map
  const I = L.iot;
  $('#tiles').innerHTML = [['Temperature', minus(I.temp_c), '°C', 'cold'], ['Humidity', I.humidity_pct, '%'], ['Pressure', I.pressure_hpa, 'hPa']]
    .map(([k, v, u, c]) => `<div class="tile ${c || ''}"><div class="k">${k}</div><div class="v">${v}<small>${u}</small></div></div>`).join('');
  const DEV = [54.8998, 23.9616];                 // Santakos slėnis, K. Baršausko g. 59, Kaunas (OSM Nominatim), approximate
  const mapEl = $('#iotmap');
  if (window.L && mapEl) {
    const m = window.L.map(mapEl, { zoomControl: false, attributionControl: true, scrollWheelZoom: false, dragging: !matchMedia('(pointer: coarse)').matches });
    window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', { maxZoom: 16,
      attribution: 'Tiles © Esri, HERE, Garmin, © OpenStreetMap contributors' }).addTo(m);
    m.fitBounds([[54.5, 23.15], [55.15, 24.6]], { padding: [10, 10] });
    const dev = window.L.marker(DEV, { icon: window.L.divIcon({ className: '', html: '<div class="devpin"><span></span></div>', iconSize: [0, 0] }) }).addTo(m);
    dev.bindTooltip('Our kit · Kaunas', { permanent: true, direction: 'top', offset: [0, -14], className: 'devtip' });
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

  // Planned sensor network: ~24 nationwide points in real forest, one per large block.
  const netEl = $('#netmap');
  if (window.L && netEl && window.SENSORS) {
    const nm = window.L.map(netEl, { zoomControl: false, attributionControl: true, scrollWheelZoom: false, dragging: !matchMedia('(pointer: coarse)').matches, zoomSnap: 0.25 });
    window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', { maxZoom: 12,
      attribution: 'Tiles © Esri · forest mask: Hansen GFC treecover2000' }).addTo(nm);
    const netPts = (window.SENSORS.points || []).map(s => [s[0], s[1]]);
    const fitNet = () => {
      if (netPts.length) nm.fitBounds(netPts, { padding: [18, 18], maxZoom: 8 });
      else nm.fitBounds([[53.96, 21.7], [56.42, 26.5]], { padding: [12, 12] });
    };
    fitNet();
    netPts.forEach(s => {
      window.L.circleMarker(s, { radius: 4, color: '#7ef0a6', weight: 1, fillColor: '#7ef0a6', fillOpacity: .6, opacity: .9 }).addTo(nm);
    });
    window._netMap = nm;
    new ResizeObserver(() => { nm.invalidateSize(); fitNet(); }).observe(netEl);
  }

  // ---------- 02 · Europe timber map
  const E = window.EUROPE;
  const S = L.stats, N0 = L.names, M = L.map, C0 = M.cent;
  const useE = E && E.flows && E.flows.length;
  const fmtMt = t => (t / 1e6).toFixed(1).replace(/\.0$/, '');
  if (useE) {
    const N = E.names, C = E.cent;
    const THRESH_HI = E.threshold_hi || 100000;
    const THRESH_LO = E.threshold_lo || 10000;
    let prod = 'all', thresh = THRESH_HI;
    const kt = t => t >= 100000 ? `${Math.round(t/1000).toLocaleString('en-GB')} kt` : `${fmt(t)} t`;
    const setCopy = () => {
      const n = E.flows.filter(f => f.t >= thresh).length;
      const countries = new Set();
      E.flows.filter(f => f.t >= thresh).forEach(f => { countries.add(f.from); countries.add(f.to); });
      const drawn = E.flows.filter(f => f.t >= thresh).reduce((s, f) => s + f.t, 0);
      $('#flowLead').textContent = `${fmtMt(S.total_t)} million tonnes of roundwood crossed borders inside the EU in 2024. This map also follows sawnwood and wood chips, and trade with Norway, Britain, Switzerland, Ukraine and the western Balkans. Every line is a flow of at least ${fmt(thresh)} tonnes.`;
      const howto = $('#howto');
      if (howto) howto.innerHTML = `<h3>How to read this</h3>
        <p>Line thickness is tonnes traded in 2024, as reported by the EU side (Eurostat Comext DS-045409). We draw every flow of at least ${fmt(thresh)} tonnes in roundwood (HS 4403), sawnwood (HS 4407) and fuelwood or chips (HS 4401) — ${n} flows among ${countries.size} European countries. Use the buttons to view one product at a time, or to lower the threshold. Paths follow real roads (OSRM on OpenStreetMap); sea legs follow the maritime network between real ports, so the line stays on water. The gold point is the shortest-haul location for the large flows, a simple calculation.</p>`;
      const top = E.flows.filter(f => f.t >= thresh).slice().sort((a,b)=>b.t-a.t)[0];
      $('#stats').innerHTML = [
        [`${fmtMt(S.total_t)} Mt`, 'roundwood traded between EU countries, 2024'],
        [`${fmtMt(drawn)} Mt`, `drawn here: every European flow of ${fmt(thresh)} tonnes or more, three products`],
        top ? [`${fmtMt(top.t)} Mt`, `largest line: ${N[top.from] || top.from} → ${N[top.to] || top.to} (${top.prod})`] : ['', '']
      ].filter(x => x[0]).map(([b,s]) => `<div class="stat"><b>${b}</b><span>${s}</span></div>`).join('');
      const note = $('#flownote');
      if (note) note.textContent = `Each line is a single product meeting the ${fmt(thresh)}-tonne threshold. Each country is drawn from one timber hub, so southern Italy, southern Spain and northern Norway can look empty even when national totals are large. Greece and Bulgaria have no flow of 100,000 tonnes; they appear when the threshold is 10,000.`;
    };
    const parseRings = (d) => {
      const rings = [];
      let ring = [];
      const re = /([MLZmlz])([^MLZmlz]*)/g;
      let m;
      while ((m = re.exec(d || ''))) {
        const cmd = m[1].toUpperCase();
        const nums = (m[2].match(/-?\d*\.?\d+/g) || []).map(Number);
        if (cmd === 'M') {
          if (ring.length) rings.push(ring);
          ring = [];
          for (let i = 0; i < nums.length; i += 2) ring.push([nums[i + 1], nums[i]]);
        } else if (cmd === 'L') {
          for (let i = 0; i < nums.length; i += 2) ring.push([nums[i + 1], nums[i]]);
        } else if (cmd === 'Z') {
          if (ring.length) { rings.push(ring); ring = []; }
        }
      }
      if (ring.length) rings.push(ring);
      return rings;
    };

    const mapEl = $('#map');
    const LL = window.L;
    const W = E.w, H = E.h;
    const FlowCRS = LL.extend({}, LL.CRS.Simple, { transformation: new LL.Transformation(1, 0, 1, 0) });
    const fmap = LL.map(mapEl, {
      crs: FlowCRS,
      zoomControl: false,
      attributionControl: false,
      minZoom: -2,
      maxZoom: 6,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      scrollWheelZoom: false,
      boxZoom: true,
      doubleClickZoom: true,
      touchZoom: true,
      dragging: true,
      bounceAtZoomLimits: false,
      maxBounds: [[-60, -60], [H + 60, W + 60]],
      maxBoundsViscosity: 0.7,
      keyboard: true
    });
    LL.control.zoom({ position: 'topright' }).addTo(fmap);
    // Default view: hubs covering the densest ~90% of ≥100 kt volume (central /
    // northern Europe and the Baltic). Iberia, the south-east and empty ocean
    // stay on the map and can be reached by zooming out.
    const denseBounds = (() => {
      const raw = E.flows.filter(f => f.t >= THRESH_HI);
      const merged = new Map();
      raw.forEach(f => {
        const k = f.from + '-' + f.to, cur = merged.get(k);
        if (!cur) merged.set(k, { ...f });
        else cur.t += f.t;
      });
      const list = [...merged.values()];
      const total = list.reduce((s, f) => s + f.t, 0) || 1;
      let cx = 0, cy = 0, ww = 0;
      list.forEach(f => {
        [f.from, f.to].forEach(k => {
          const c = C[k]; if (!c) return;
          cx += c[0] * f.t; cy += c[1] * f.t; ww += f.t;
        });
      });
      if (ww) { cx /= ww; cy /= ww; }
      const ranked = list.map(f => {
        const a = C[f.from], b = C[f.to];
        const mx = a && b ? (a[0] + b[0]) / 2 : cx, my = a && b ? (a[1] + b[1]) / 2 : cy;
        return { f, d: Math.hypot(mx - cx, my - cy) };
      }).sort((A, B) => A.d - B.d);
      let acc = 0, xs = [], ys = [];
      for (const { f } of ranked) {
        acc += f.t;
        [f.from, f.to].forEach(k => { if (C[k]) { xs.push(C[k][0]); ys.push(C[k][1]); } });
        if (acc / total >= 0.9 && xs.length) break;
      }
      if (!xs.length) return [[0, 0], [H, W]];
      const padX = Math.max(16, (Math.max(...xs) - Math.min(...xs)) * 0.05);
      const padY = Math.max(16, (Math.max(...ys) - Math.min(...ys)) * 0.05);
      return [[Math.min(...ys) - padY, Math.min(...xs) - padX], [Math.max(...ys) + padY, Math.max(...xs) + padX]];
    })();
    const fullBounds = [[0, 0], [H, W]];
    const edgePad = matchMedia('(max-width: 860px)').matches ? [12, 10] : [12, 12];
    fmap.fitBounds(fullBounds, { padding: [8, 8], animate: false });
    fmap.setMinZoom(fmap.getZoom() - 0.15);
    fmap.fitBounds(denseBounds, { padding: edgePad, animate: false });
    // A wide map frame would otherwise letterbox Iberia back in; nudge in so the default stays on the dense belt.
    const trim = ['ES','PT','GR','BG','TR'];
    const z0 = fmap.getZoom();
    let z = z0;
    const stillShowing = () => {
      const b = fmap.getBounds();
      return trim.some(k => C[k] && b.contains([C[k][1], C[k][0]]));
    };
    while (stillShowing() && z < z0 + 1) {
      z += 0.25;
      fmap.setZoom(z, { animate: false });
    }
    fmap.setMaxZoom(fmap.getZoom() + 5);
    mapEl._flowMap = fmap;
    window._flowMap = fmap;
    window._flowDenseBounds = denseBounds;

    let armed = false;
    const arm = (on) => {
      armed = on;
      mapEl.classList.toggle('armed', on);
    };
    mapEl.addEventListener('pointerdown', () => arm(true));
    document.addEventListener('pointerdown', e => { if (!mapEl.contains(e.target)) arm(false); });
    mapEl.addEventListener('wheel', e => {
      if (!(armed || e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      const dy = e.deltaY;
      const step = Math.abs(dy) > 40 ? Math.sign(dy) * 0.4 : dy * 0.01;
      const z = Math.max(fmap.getMinZoom(), Math.min(fmap.getMaxZoom(), fmap.getZoom() - step));
      fmap.setZoomAround(fmap.mouseEventToLatLng(e), z, { animate: false });
    }, { passive: false });

    const landGroup = LL.layerGroup().addTo(fmap);
    const flowGroup = LL.layerGroup().addTo(fmap);
    const uiGroup = LL.layerGroup().addTo(fmap);
    const pcanvas = LL.DomUtil.create('canvas', 'flow-particles', mapEl);
    pcanvas.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none;z-index:650;';
    const pctx = pcanvas.getContext('2d');

    const euSet = new Set(E.eu);
    E.countries.forEach(c => {
      parseRings(c.d).forEach(ring => {
        if (ring.length < 3) return;
        const isLT = c.iso === 'LT';
        LL.polygon(ring, {
          color: isLT ? 'rgba(126,240,166,.45)' : 'rgba(126,240,166,.12)',
          weight: 0.7,
          fillColor: isLT ? '#173a2b' : (euSet.has(c.iso) ? '#10241d' : '#0c1a17'),
          fillOpacity: 1,
          interactive: false
        }).addTo(landGroup);
      });
    });

    const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    const cumlen = pts => {
      const c = [0];
      let t = 0;
      for (let i = 1; i < pts.length; i++) { t += dist(pts[i - 1], pts[i]); c.push(t); }
      return c;
    };
    const atLen = (pts, cum, len) => {
      const total = cum[cum.length - 1];
      if (!total) return pts[0];
      let s = ((len % total) + total) % total;
      for (let i = 1; i < cum.length; i++) {
        if (s <= cum[i]) {
          const span = cum[i] - cum[i - 1] || 1, f = (s - cum[i - 1]) / span;
          return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f];
        }
      }
      return pts[pts.length - 1];
    };

    let particles = [], visible = true, animId = 0;
    const sizeCanvas = () => {
      const r = mapEl.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
      pcanvas.width = Math.max(1, r.width * dpr);
      pcanvas.height = Math.max(1, r.height * dpr);
      pcanvas.style.width = r.width + 'px';
      pcanvas.style.height = r.height + 'px';
      pctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const tick = now => {
      animId = requestAnimationFrame(tick);
      const w = mapEl.clientWidth, h = mapEl.clientHeight;
      pctx.clearRect(0, 0, w, h);
      if (RM || !visible || !particles.length) return;
      const t = now / 1000;
      for (const P of particles) {
        const ll = atLen(P.pts, P.cum, P.speed * t + P.off);
        const pt = fmap.latLngToContainerPoint(ll);
        if (pt.x < -20 || pt.y < -20 || pt.x > w + 20 || pt.y > h + 20) continue;
        const g = pctx.createRadialGradient(pt.x, pt.y, 0, pt.x, pt.y, P.r * 3.4);
        g.addColorStop(0, P.glow);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        pctx.fillStyle = g;
        pctx.beginPath(); pctx.arc(pt.x, pt.y, P.r * 3.4, 0, Math.PI * 2); pctx.fill();
        pctx.fillStyle = P.fill;
        pctx.beginPath(); pctx.arc(pt.x, pt.y, P.r, 0, Math.PI * 2); pctx.fill();
      }
    };

    const COLORS = {
      roundwood: { line: '#3fb6d8', glow: 'rgba(63,182,216,.85)', fill: '#c9eef8' },
      sawnwood:  { line: '#e8b86d', glow: 'rgba(232,184,109,.85)', fill: '#ffe8c2' },
      chips:     { line: '#8b9cff', glow: 'rgba(139,156,255,.85)', fill: '#d4dbff' },
      lt:        { line: '#7ef0a6', glow: 'rgba(126,240,166,.95)', fill: '#eafff1' }
    };

    const drawFlows = () => {
      flowGroup.clearLayers();
      uiGroup.clearLayers();
      const raw = E.flows.filter(f => f.t >= thresh && (prod === 'all' || f.prod === prod));
      const list = prod === 'all' ? (() => {
        const m = new Map();
        raw.forEach(f => {
          const k = f.from + '-' + f.to;
          const cur = m.get(k);
          if (!cur) m.set(k, { ...f, _dom: f.t });
          else {
            cur.t += f.t;
            if (f.t > (cur._dom || 0)) { cur.prod = f.prod; cur._dom = f.t; cur.d = f.d; cur.mode = f.mode; }
          }
        });
        return [...m.values()].sort((a, b) => b.t - a.t);
      })() : raw.slice().sort((a, b) => b.t - a.t);
      particles = [];
      if (!list.length) return;
      const maxT = list[0].t;
      list.forEach((f, i) => {
        const rings = parseRings(f.d);
        const pts = rings[0];
        if (!pts || pts.length < 2) return;
        const w = 0.8 + 5.6 * Math.sqrt(f.t / maxT);
        const col = f.lt ? COLORS.lt : (COLORS[f.prod] || COLORS.roundwood);
        LL.polyline(pts, {
          className: `flow-arc ${f.prod} ${f.lt ? 'lt' : ''} ${f.mode || ''}`,
          color: col.line,
          weight: w,
          opacity: f.lt ? 0.95 : 0.55,
          interactive: true,
          lineCap: 'round',
          lineJoin: 'round'
        }).bindTooltip(`${N[f.from] || f.from} → ${N[f.to] || f.to}: ${fmt(f.t)} t of ${f.prod} in 2024`, { sticky: true, opacity: 0.92 }).addTo(flowGroup);
        if (!RM && i < 42) {
          LL.polyline(pts, {
            className: `flow-dash ${f.mode || ''} ${f.lt ? 'lt' : ''}`,
            color: f.lt ? '#eafff1' : '#fff',
            weight: Math.max(1.1, w * 0.55),
            opacity: 0.4,
            interactive: false,
            lineCap: 'round'
          }).addTo(flowGroup);
        }
        if (!RM && (f.lt || i < 36)) {
          const cum = cumlen(pts);
          if (cum[cum.length - 1] > 8) {
            const nPkt = f.t > maxT * 0.35 ? 2 : 1;
            for (let k = 0; k < nPkt; k++) {
              particles.push({
                pts, cum,
                speed: (28 + (i % 8) * 5) * (f.mode === 'sea' ? 1 : 0.5),
                off: (cum[cum.length - 1] / nPkt) * k + i * 17,
                r: f.lt ? 2.6 : 2.2,
                glow: col.glow,
                fill: col.fill
              });
            }
          }
        }
      });
      const nodes = [...new Set(list.flatMap(f => [f.from, f.to]))];
      nodes.forEach(k => {
        if (!C[k]) return;
        const [x, y] = C[k];
        LL.circleMarker([y, x], {
          radius: k === 'LT' ? 4.5 : 3,
          color: k === 'LT' ? '#eafff1' : '#7ef0a6',
          weight: 0,
          fillColor: k === 'LT' ? '#eafff1' : '#7ef0a6',
          fillOpacity: k === 'LT' ? 1 : 0.8,
          interactive: false
        }).addTo(uiGroup);
      });
      const labels = ['NO','SE','GB','FI','LV','LT','PL','DE','AT','FR','ES','PT','IT','RO','UA','CH','IE','NL','CZ','GR','BG','DK','EE','HU','SK','SI','HR'].filter(k => C[k] && nodes.includes(k));
      labels.forEach(k => {
        const [x, y] = C[k];
        LL.marker([y, x], {
          interactive: false,
          icon: LL.divIcon({ className: 'flow-label', html: N[k], iconSize: [80, 16], iconAnchor: [-6, 16] })
        }).addTo(uiGroup);
      });
      const B = E.best;
      if (B) {
        // Label sits in emptier North-Sea space, joined by a thin leader, so it does not cover the routes.
        const lx = B.x - 78, ly = B.y - 96;
        LL.circleMarker([B.y, B.x], { radius: 9, color: '#fcd34d', weight: 1.5, fill: false, className: 'flow-best-ring', interactive: false }).addTo(uiGroup);
        LL.circleMarker([B.y, B.x], { radius: 5, color: '#fcd34d', weight: 0, fillColor: '#fcd34d', fillOpacity: 1, interactive: false }).addTo(uiGroup);
        LL.polyline([[B.y, B.x], [ly, lx]], {
          color: '#fcd34d', weight: 1.15, opacity: 0.85, interactive: false, className: 'flow-best-leader'
        }).addTo(uiGroup);
        LL.marker([ly, lx], {
          interactive: false,
          icon: LL.divIcon({ className: 'flow-best-label', html: `<div class="best-box">Least-haul point<div class="best-sub">~${B.lon}° E, ${B.lat}° N</div></div>`, iconSize: [1, 1], iconAnchor: [0, 0] })
        }).addTo(uiGroup);
      }
    };

    const prodBox = $('#flowprod');
    const PRODS = [['all','All products'],['roundwood','Roundwood'],['sawnwood','Sawnwood'],['chips','Chips & fuelwood']];
    if (prodBox) {
      prodBox.innerHTML = PRODS.map(([id,l]) => `<button type="button" data-prod="${id}" class="${id==='all'?'on':''}">${l}</button>`).join('');
      prodBox.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        prod = b.dataset.prod;
        prodBox.querySelectorAll('button').forEach(x => x.classList.toggle('on', x===b));
        setCopy(); drawFlows();
      });
    }
    const thBox = $('#flowth');
    if (thBox) {
      thBox.innerHTML = `<button type="button" data-th="${THRESH_HI}" class="on">≥ ${Math.round(THRESH_HI/1000)} kt</button><button type="button" data-th="${THRESH_LO}">≥ ${Math.round(THRESH_LO/1000)} kt</button>`;
      thBox.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        thresh = +b.dataset.th;
        thBox.querySelectorAll('button').forEach(x => x.classList.toggle('on', x===b));
        setCopy(); drawFlows();
      });
    }

    new ResizeObserver(() => { fmap.invalidateSize(); sizeCanvas(); }).observe(mapEl);
    const ioFlow = new IntersectionObserver(es => {
      visible = es.some(e => e.isIntersecting);
      if (visible) { fmap.invalidateSize(); sizeCanvas(); }
    }, { threshold: 0.15 });
    ioFlow.observe(mapEl);
    sizeCanvas();
    if (!RM) requestAnimationFrame(tick);

    setCopy();
    drawFlows();
    $('#fsrc').textContent = E.sources.join(' ');
  } else {
    $('#flowLead').textContent = `${mt(S.total_t)} million tonnes of roundwood crossed EU borders in 2024.`;
    $('#stats').innerHTML = '';
  }

  // ---------- 03 · one zoomable clearance map, swipe + auto-tour
  const PERU = [
    { id: 'ata', tab: 'Atahualpa, Peru', thumb: 'assets/atahualpa_after.jpg',
      vt: 'Papers say harvested. The forest is still there.',
      vs: 'Permit revoked by OSINFOR. 1,884 m³ moved without authorisation.',
      copy: 'A permit in Loreto said a volume had been harvested from this forest. The satellite shows the trees still standing, so the wood that travelled on that paperwork came from somewhere else — a forest cut without a permit.',
      src: 'Sentinel-2, 23 Jul 2017 / 26 Sep 2019 · OSINFOR, permit 16-LOR-SL/PER-FMC-2016-003' },
    { id: 'vq', tab: 'Arco Iris, Peru', thumb: 'assets/vq_after.jpg',
      vt: 'Papers say harvested. No logging seen.',
      vs: 'Sanctioned by OSINFOR. 744 m³ moved without authorisation.',
      copy: 'Same pattern, a second permit: the paperwork claimed a harvest, inspectors found the trees still standing, and the satellite agrees.',
      src: 'Landsat 8, 12 Sep 2015 / 1 Aug 2017 · OSINFOR, permit 16-MAY/C-D-009-14' },
    { id: 'ctl', tab: 'Ucayali, Peru', thumb: 'assets/control_after.jpg',
      vt: 'Papers say harvested. Space agrees.',
      vs: 'OSINFOR found the volumes justified. This is what honest looks like.',
      copy: 'In Ucayali the permit says logging and the satellite shows logging. Nothing to flag.',
      src: 'Sentinel-2, 12 Sep 2023 / 11 Sep 2024 · OSINFOR, permit 25-PUC/C-DE-CPC/002-12' },
  ];
  const peruBox = $('#peru');
  if (peruBox) peruBox.innerHTML = PERU.map(c => `<article><img src="${c.thumb}" alt=""><div><h4>${c.tab}</h4><p><b>${c.vt}</b> ${c.vs} ${c.copy}</p><div class="src">${c.src}</div></div></article>`).join('');

  const modal = $('#launder');
  const openModal = () => { if (!modal) return; modal.hidden = false; $('#launderx')?.focus(); };
  const closeModal = () => { if (!modal) return; modal.hidden = true; };
  $('#howlink')?.addEventListener('click', openModal);
  $('#launderx')?.addEventListener('click', closeModal);
  modal?.addEventListener('click', e => { if (e.target === modal) closeModal(); });
  addEventListener('keydown', e => { if (e.key === 'Escape' && modal && !modal.hidden) closeModal(); });


  // ---------- 03b · find who did it: 5-step responsibility chain for the selected clearing
  const CH = window.CHAIN;
  const chainSel = $('#chainsel'), chainSteps = $('#chainsteps');
  const range = (a, b) => {
    const [ya, ma, da] = a.split('-').map(Number), [yb, mb, db] = b.split('-').map(Number);
    const M = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    if (ya === yb && ma === mb) return `${da}–${db} ${M[ma-1]} ${ya}`;
    if (ya === yb) return `${da} ${M[ma-1]} – ${db} ${M[mb-1]} ${ya}`;
    return `${fmtDate(a)} – ${fmtDate(b)}`;
  };
  const cstep = (n, k, ok, v, d, src) => `<li class="st ${typeof ok === 'string' ? ok : ok ? 'ok' : 'todo'}"><i class="dot" aria-hidden="true">${n}</i>
      <div class="st-k">${k}</div><div class="st-v">${v}</div><div class="st-d">${d}</div><div class="st-s">${src}</div></li>`;
  const renderChain = (c, reg) => {
    if (!CH || !chainSteps || !c) return;
    const x = CH.clearings[c.id]; if (!x) return;
    const L1 = x.lt1, ha = L1 ? L1.ha : c.ha, haS = ha.toFixed(2);
    const where = [x.forestry && `${x.forestry} forestry`, x.block && `block ${x.block}`, x.stand && `stand ${x.stand}`].filter(Boolean).join(', ');
    // 1 · land plot -> owner
    const plotV = x.plot ? `Plot ${x.plot}` : x.uniq ? `Plot no. ${x.uniq}` : 'Plot not resolved';
    let own;
    if (x.owner === 'state' && x.use === 'forest') own = `State forest. Check with the state forest enterprise’s ${x.unit} unit: it holds the felling and contractor records.`;
    else if (x.owner === 'state' && x.use === 'defence') own = 'State land for national defence. The trustee is listed in the Real Estate Register.';
    else if (x.owner === 'state') own = 'State land. The trustee is listed in the Real Estate Register.';
    else if (x.owner === 'private') own = 'Not state land. Owner via a Real Estate Register lookup (inspectors).';
    else own = 'Owner via a Real Estate Register lookup (inspectors).';
    // 3 · when
    const s2 = L1 ? L1.s2 : x.s2, s1 = L1 ? L1.s1 : x.s1;
    const whenV = s1 ? range(s1[0], s1[1]) : range(s2[0], s2[1]);
    const whenD = s1 ? `Radar shows the canopy gone between these passes. Optical: ${L1 ? 'intact' : 'forest'} ${fmtDate(s2[0])}, ${L1 ? 'cut seen' : 'cleared'} ${fmtDate(s2[1])}.`
                     : 'Between two clear Sentinel-2 scenes. Radar shows no single clear drop here.';
    const whenS = s1 ? `Sentinel-1 radar, ${s1[2].toFixed(1)} dB drop vs the forest around it · Sentinel-2` : 'Sentinel-2 L2A';
    // 4 · timber trail
    const trail = L1
      ? cstep(4, 'Timber trail', 'ex', `${L1.loads} loads`, `${L1.trucks} trucks, delivered to ${L1.buyers.join(' and ')}.`, 'Example waybills, not real companies')
      : cstep(4, 'Timber trail', false, 'Not connected', 'Transport documents for loads leaving this plot in that window would name the truck, carrier and buyer.', 'Waybills (State Tax Inspectorate i.VAZ) are not public: integration');
    // 5 · volume
    const est = L1 ? L1.est : x.est;
    const vol = L1
      ? cstep(5, 'Volume check', true, `${minus(fmt(est[1] - L1.claimed))} m³`, `This cut can yield at most ${fmt(est[1])} m³; the example waybills claim ${fmt(L1.claimed)} m³.`, `${haS} ha × ${CH.yield[0]}–${CH.yield[1]} m³/ha, VMT forest inventory 2024`)
      : cstep(5, 'Volume check', true, `${fmt(est[0])}–${fmt(est[1])} m³`, 'Estimated wood removed. Compared with the paperwork once transport records are connected.', `${haS} ha × ${CH.yield[0]}–${CH.yield[1]} m³/ha, VMT forest inventory 2024`);
    chainSteps.innerHTML =
      cstep(1, 'Land plot → owner', true, plotV, own, 'Registrų centras cadastre · state-land register layer') +
      cstep(2, 'Permit check', false, 'Not connected', `Compare ${haS} ha with State Forest Service permits for ${where || 'this plot'}.`, 'VMT permit map has no open data feed: integration') +
      cstep(3, 'When', true, whenV, whenD, whenS) + trail + vol;
    if (chainSel) chainSel.textContent = `${L1 ? 'LT1' : 'Clearing'} · ${haS} ha · ${shortName(reg)}`;
    const box = $('#chain');
    if (box && !RM) { box.classList.remove('swap'); void box.offsetWidth; box.classList.add('swap'); }
  };
  const chainDefault = reg => reg && (reg.clearings.find(c => c.lt1) || reg.clearings.slice().sort((a, b) => b.ha - a.ha)[0]);

  const CL = window.CLEARINGS;
  const capEl = $('#tourcap');
  const swipe = $('#swipe');
  let cmap, region, selected, beforeLayer, afterLayer, polyLayer, tourTimer, touring = false, userStopped = false, programmatic = false;

  const setSwipe = pct => {
    const x = Math.max(0, Math.min(100, pct));
    if (swipe) swipe.style.setProperty('--x', x + '%');
    const pane = cmap && cmap.getPane('afterPane');
    if (pane) pane.style.clipPath = `inset(0 0 0 ${x}%)`;
  };

  const showCaption = c => {
    if (!capEl || !region || !c) { if (capEl) capEl.hidden = true; return; }
    const lt1ha = c.lt1 && window.CHAIN && window.CHAIN.clearings[c.id] && window.CHAIN.clearings[c.id].lt1 ? window.CHAIN.clearings[c.id].lt1.ha : null;
    const ha = lt1ha ? lt1ha.toFixed(2) : c.ha >= 10 ? c.ha.toFixed(1) : c.ha.toFixed(2);
    const dates = `${fmtDate(region.dates[0])} – ${fmtDate(region.dates[1])}`;
    const lt1 = c.lt1 ? `<div class="lt1line">LT1: paperwork claims 2,144 m³, satellite shows 990 m³</div>` : '';
    capEl.innerHTML = `<b>${ha} ha</b><div class="subc">${shortName(region)} · ${dates}</div>${lt1}`;
    capEl.hidden = false;
  };

  const stylePoly = (layer, c, on) => {
    layer.setStyle({
      color: c.lt1 ? '#ff6b6b' : on ? '#fff' : '#00e8e8',
      weight: c.lt1 || on ? 2.6 : 1.6,
      fillColor: c.lt1 ? '#ff6b6b' : '#00e8e8',
      fillOpacity: on ? 0.16 : 0.06,
      opacity: 0.95
    });
  };

  const regionOf = c => CL.regions.find(r => r.clearings.some(x => x.id === c.id));
  const zoomFor = c => (c.ha >= 2.5 ? 15 : 16);

  let sweepId = 0;
  const stopSweep = () => { if (sweepId) { cancelAnimationFrame(sweepId); sweepId = 0; } };
  const startSweep = () => {
    stopSweep();
    if (RM) return;
    const t0 = performance.now();
    const tick = now => {
      setSwipe(50 + 16 * Math.sin((now - t0) / 8000 * 2 * Math.PI));
      sweepId = requestAnimationFrame(tick);
    };
    sweepId = requestAnimationFrame(tick);
  };

  const stopTour = () => {
    touring = false;
    if (tourTimer) { clearTimeout(tourTimer); tourTimer = null; }
    stopSweep();
  };

  const notable = (list, n = 6) => {
    const ranked = list.slice().sort((a, b) => b.ha - a.ha);
    const out = ranked.filter(c => c.ha >= 1 || c.lt1).slice(0, n);
    const lt1 = list.find(c => c.lt1);
    if (lt1 && !out.some(c => c.id === lt1.id)) out.splice(Math.min(1, out.length), 0, lt1);
    return out;
  };

  const tourOrder = list => {
    const q = notable(list, 8);
    const lt1 = q.find(c => c.lt1);
    return lt1 ? [lt1, ...q.filter(c => c !== lt1)] : q;
  };

  const mixedOrder = () => {
    const queues = CL.regions.map(r => {
      const q = notable(r.clearings, 6);
      const lt1 = q.find(c => c.lt1);
      return lt1 ? [lt1, ...q.filter(c => c !== lt1)] : q;
    });
    const heads = queues.map((q, i) => q[0] && [q[0].ha, i]).filter(Boolean).sort((a, b) => b[0] - a[0]);
    if (!heads.length) return [];
    let next = heads[0][1];
    const idx = queues.map(() => 0), order = [];
    for (let guard = 0; order.length < 12 && guard < 40; guard++) {
      if (idx[next] < queues[next].length) order.push(queues[next][idx[next]++]);
      const other = queues.findIndex((q, i) => i !== next && idx[i] < q.length);
      if (other >= 0) next = other;
      else {
        const any = queues.findIndex((q, i) => idx[i] < q.length);
        if (any < 0) break;
        next = any;
      }
    }
    return order;
  };

  const applyRegion = id => {
    if (!CL || !CL.regions || !cmap) return;
    const next = CL.regions.find(r => r.id === id) || CL.regions[0];
    region = next;
    document.querySelectorAll('#regions button').forEach(b => b.classList.toggle('on', b.dataset.region === region.id));
    $('#blB').textContent = fmtDate(region.dates[0]);
    $('#blA').textContent = fmtDate(region.dates[1]);
    const allN = CL.regions.reduce((s, r) => s + r.n, 0);
    const allHa = CL.regions.reduce((s, r) => s + r.ha, 0);
    $('#pgstats').innerHTML = `<b>${allN}</b> clearings · <b>${allHa.toFixed(1)} ha</b> across ${CL.regions.map(r => r.name.split(',')[0]).join(' and ')}`;
    const [w,s,e,n] = region.bbox;
    const bounds = window.L.latLngBounds([[s, w],[n, e]]);
    if (beforeLayer) cmap.removeLayer(beforeLayer);
    if (afterLayer) cmap.removeLayer(afterLayer);
    if (polyLayer) cmap.removeLayer(polyLayer);
    beforeLayer = window.L.imageOverlay(region.before, bounds, { pane: 'beforePane', opacity: 1, interactive: false });
    afterLayer = window.L.imageOverlay(region.after, bounds, { pane: 'afterPane', opacity: 1, interactive: false });
    beforeLayer.addTo(cmap);
    afterLayer.addTo(cmap);
    polyLayer = window.L.layerGroup();
    region.clearings.forEach(c => {
      const latlngs = c.ll.map(([lo, la]) => [la, lo]);
      const poly = window.L.polygon(latlngs, { pane: 'polyPane', color: c.lt1 ? '#ff6b6b' : '#00e8e8', weight: 1.6, fillOpacity: 0.06 });
      poly._clearing = c;
      poly.on('click', () => { userStopped = true; stopTour(); visit(c, true); });
      poly.addTo(polyLayer);
    });
    polyLayer.addTo(cmap);
    setSwipe(50);
  };

  const visit = (c, fly) => {
    const dest = regionOf(c);
    if (dest && (!region || dest.id !== region.id)) {
      applyRegion(dest.id);
      fly = 'cut';
    }
    selected = c;
    if (polyLayer) polyLayer.eachLayer(l => stylePoly(l, l._clearing, l._clearing === c));
    showCaption(c);
    renderChain(c, region);
    setSwipe(50);
    if (cmap && fly !== false) {
      programmatic = true;
      const z = zoomFor(c);
      if (fly === 'cut' || RM) {
        cmap.setView([c.lat, c.lon], z, { animate: false });
        programmatic = false;
      } else {
        cmap.flyTo([c.lat, c.lon], z, { duration: 1.35 });
        cmap.once('moveend', () => { programmatic = false; });
      }
    }
    if (!RM && touring) startSweep();
    else if (RM) setSwipe(50);
  };

  const startTour = (order) => {
    stopTour();
    if (!cmap || !CL) return;
    const seq = (order && order.length) ? order : mixedOrder();
    if (!seq.length) return;
    if (RM || userStopped) { visit(seq[0], 'cut'); return; }
    touring = true;
    let i = 0;
    const step = () => {
      if (!touring) return;
      visit(seq[i], true);
      i = (i + 1) % seq.length;
      tourTimer = setTimeout(step, 7000);
    };
    step();
  };

  const loadRegion = (id, opts = {}) => {
    const restartTour = !opts.keepTourState;
    if (restartTour) userStopped = false;
    applyRegion(id);
    renderChain(chainDefault(region), region);
    if (restartTour) startTour(tourOrder(region.clearings));
  };

  const el = $('#clearmap');
  if (window.L && el && CL && CL.regions) {
    cmap = window.L.map(el, {
      zoomControl: false,
      scrollWheelZoom: false,
      touchZoom: false,
      doubleClickZoom: false,
      boxZoom: false,
      keyboard: false,
      dragging: true,
      zoomSnap: 0.25,
      minZoom: 15,
      maxZoom: 16
    });
    window.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 18, attribution: 'Tiles © Esri · clearings from Sentinel-2'
    }).addTo(cmap);
    cmap.createPane('beforePane');
    cmap.createPane('afterPane');
    cmap.createPane('polyPane');
    cmap.getPane('beforePane').style.zIndex = 401;
    cmap.getPane('afterPane').style.zIndex = 402;
    cmap.getPane('afterPane').classList.add('after-pane');
    cmap.getPane('polyPane').style.zIndex = 450;
    cmap.getPane('polyPane').style.pointerEvents = 'auto';

    const onUser = () => {
      if (programmatic) return;
      if (touring) { userStopped = true; stopTour(); }
    };
    cmap.on('dragstart', onUser);
    cmap.on('zoomstart', onUser);
    cmap.on('mousedown', onUser);
    el.addEventListener('wheel', onUser, { passive: true });
    el.addEventListener('touchstart', onUser, { passive: true });

    const hit = $('#swipehit');
    let dragging = false;
    const pctFromEvent = ev => {
      const r = el.getBoundingClientRect();
      const x = (ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left;
      return (x / r.width) * 100;
    };
    const down = ev => { dragging = true; userStopped = true; stopTour(); setSwipe(pctFromEvent(ev)); ev.preventDefault(); };
    const move = ev => { if (!dragging) return; setSwipe(pctFromEvent(ev)); ev.preventDefault(); };
    const up = () => { dragging = false; };
    hit?.addEventListener('pointerdown', down);
    addEventListener('pointermove', move);
    addEventListener('pointerup', up);
    addEventListener('pointercancel', up);

    $('#regions').innerHTML = CL.regions.map((r, i) => `<button type="button" class="${i ? '' : 'on'}" data-region="${r.id}" role="tab">${r.name.split(',')[0]}</button>`).join('');
    $('#regions').addEventListener('click', e => {
      const b = e.target.closest('[data-region]'); if (!b) return;
      loadRegion(b.dataset.region);
    });

    new ResizeObserver(() => { cmap.invalidateSize(); setSwipe(parseFloat(getComputedStyle(swipe).getPropertyValue('--x')) || 50); }).observe(el);

    // Frame the map when it first has a real size / enters view (Leaflet tiles stay blank if inited at 0×0).
    window._clearMap = cmap;
    window._showProtectShot = () => {
      userStopped = true;
      stopTour();
      const seq = mixedOrder();
      if (!seq.length) return;
      visit(seq[0], 'cut');
      setSwipe(50);
    };
    let booted = false;
    const boot = () => {
      if (booted) { cmap.invalidateSize(); return; }
      booted = true;
      cmap.invalidateSize();
      userStopped = false;
      applyRegion(CL.regions[0].id);
      startTour();
    };
    const root = $('#protect');
    const ioStart = new IntersectionObserver(es => {
      if (es.some(e => e.isIntersecting)) { boot(); ioStart.disconnect(); }
    }, { threshold: 0.2 });
    if (root) ioStart.observe(root);
    else boot();
  }

  // ---------- reveals
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .15 });
  document.querySelectorAll('.reveal').forEach(el => RM ? el.classList.add('in') : io.observe(el));
})();
