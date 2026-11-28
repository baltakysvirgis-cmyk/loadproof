// A birch leaf (Betula pendula): ovate-triangular blade, double-serrated margin, pointed tip,
// a thin petiole, midrib + 7 pairs of straight secondary veins, cupped and gently bent.
// Built as a real mesh (not a sprite) with a canvas texture, double-sided, with a fake translucency term.
export function makeLeaf(THREE, size = .3) {
  const LEN = size, WMAX = size * .42, NS = 7;         // blade length, half-width scale, vein pairs
  // half-width profile along the midrib, t = 0 (base) .. 1 (tip)
  const prof = t => { const b = Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.08)), .9) * Math.pow(1 - t, .35) * (1 + .25 * (1 - t));
    return Math.max(0, b) * WMAX; };
  // double serration: big teeth at each vein end, small teeth between; teeth lean towards the tip
  const serr = t => { const big = (t * NS * 1.5) % 1, small = (t * NS * 4.5) % 1;
    return (Math.pow(big, 2.2) * .085 + Math.pow(small, 2) * .03) * (t > .04 && t < .97 ? 1 : 0); };
  const NT = 160, NSd = 14, pos = [], uv = [], idx = [];
  for (let i = 0; i <= NT; i++) {
    const t = i / NT, w = prof(t) * (1 + serr(t));
    for (let j = 0; j <= NSd; j++) {
      const s = j / NSd * 2 - 1, x = s * w, y = t * LEN - LEN * .05;
      const z = .55 * Math.pow(x / WMAX, 2) * WMAX * .45        // cupped across the midrib
              - .22 * Math.pow(t, 2) * LEN                       // tip bends back
              + .02 * Math.sin(t * 9 + s * 2) * LEN * Math.abs(s); // soft ripples near the edge
      pos.push(x, y, z); uv.push(.5 + x / (2 * WMAX * 1.12), t);
    }
  }
  for (let i = 0; i < NT; i++) for (let j = 0; j < NSd; j++) {
    const a = i * (NSd + 1) + j, b = a + NSd + 1; idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();

  // texture: lamina colour, darker towards the margin, lighter midrib and veins, fine areole speckle
  const C = document.createElement('canvas'); C.width = 512; C.height = 1024; const x = C.getContext('2d');
  const grd = x.createLinearGradient(0, 0, 512, 0);
  grd.addColorStop(0, '#2f6b22'); grd.addColorStop(.5, '#5f9e34'); grd.addColorStop(1, '#2f6b22');
  x.fillStyle = grd; x.fillRect(0, 0, 512, 1024);
  const vg = x.createLinearGradient(0, 1024, 0, 0); vg.addColorStop(0, 'rgba(210,190,90,.25)'); vg.addColorStop(1, 'rgba(20,60,10,.25)');
  x.fillStyle = vg; x.fillRect(0, 0, 512, 1024);
  for (let k = 0; k < 9000; k++) { x.fillStyle = `rgba(${Math.random() < .5 ? '20,50,10' : '160,200,90'},${Math.random() * .08})`; x.fillRect(Math.random() * 512, Math.random() * 1024, 2, 2); }
  const U = (xx) => (.5 + xx / (2 * WMAX * 1.12)) * 512, V = t => (1 - t) * 1024;
  x.strokeStyle = 'rgba(214,232,150,.85)'; x.lineWidth = 6; x.lineCap = 'round';
  x.beginPath(); x.moveTo(256, V(0)); x.lineTo(256, V(.93)); x.stroke();
  x.lineWidth = 2.6; x.strokeStyle = 'rgba(200,225,140,.6)';
  for (let k = 1; k <= NS; k++) {
    const t0 = .06 + k * .11, t1 = Math.min(.98, t0 + .14), w1 = prof(t1) * .96;
    for (const sd of [-1, 1]) { x.beginPath(); x.moveTo(256, V(t0)); x.quadraticCurveTo(U(sd * w1 * .5), V(t0 + .09), U(sd * w1), V(t1)); x.stroke(); }
  }
  x.lineWidth = 1; x.strokeStyle = 'rgba(190,215,130,.25)';
  for (let k = 0; k < 120; k++) { const t = Math.random() * .9 + .05, sd = Math.random() < .5 ? -1 : 1, w = prof(t) * Math.random() * .9;
    x.beginPath(); x.moveTo(U(sd * w), V(t)); x.lineTo(U(sd * (w + WMAX * .08)), V(t + .03)); x.stroke(); }
  const map = new THREE.CanvasTexture(C); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;

  const mat = new THREE.MeshPhysicalMaterial({ map, side: THREE.DoubleSide, roughness: .5, metalness: 0, clearcoat: .35, clearcoatRoughness: .5,
    sheen: .6, sheenColor: new THREE.Color(0x9be27a), sheenRoughness: .6 });
  // fake translucency: light coming through the blade from behind tints it warm yellow-green
  mat.onBeforeCompile = sh => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <dithering_fragment>', `#include <dithering_fragment>
      float back = pow(clamp(1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition))), 0.0, 1.0), 2.0);
      gl_FragColor.rgb += vec3(.20, .30, .06) * back * .55;`);
  };
  const blade = new THREE.Mesh(g, mat);
  // petiole
  const pc = new THREE.CatmullRomCurve3([new THREE.Vector3(0, -LEN * .05, 0), new THREE.Vector3(.004, -LEN * .18, .01), new THREE.Vector3(.012, -LEN * .3, .03)]);
  const pet = new THREE.Mesh(new THREE.TubeGeometry(pc, 16, LEN * .012, 6), new THREE.MeshStandardMaterial({ color: 0x7a8a3a, roughness: .6 }));
  const leaf = new THREE.Group(); leaf.add(blade, pet);
  const inner = new THREE.Group(); inner.add(leaf); leaf.position.y = -LEN * .35;   // spin about the leaf's centre
  return inner;
}
