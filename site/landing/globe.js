// Forest OS hero: a stylised Earth with trees, and one real-looking leaf on a circular, inclined orbit.
// Physics: the orbit is a circle centred on the Earth's centre, in a fixed inclined plane, at constant angular speed
// (Kepler's laws for e = 0). Leaf, trail and orbit line live in the same scene as the Earth and use the depth buffer,
// so the planet hides them when they pass behind it.
import * as THREE from 'three';
import { makeLeaf } from './leaf.js';
const canvas = document.getElementById('globe'), hero = document.querySelector('.hero');
const FREEZE = new URLSearchParams(location.search).get('t');
const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || FREEZE !== null;
const L = window.LANDING;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, .1, 200);

scene.add(new THREE.HemisphereLight(0xcdeee0, 0x0a1410, .9));
const sun = new THREE.DirectionalLight(0xfff1dc, 2.6); sun.position.set(-5, 3, 4); scene.add(sun);
const rim = new THREE.DirectionalLight(0x7fe3d0, 1.6); rim.position.set(5, 1, -4); scene.add(rim);

// ---- Earth (centre = world origin)
const RE = 1;
const axial = new THREE.Group(); axial.rotation.z = THREE.MathUtils.degToRad(23.4); scene.add(axial);
const earth = new THREE.Group(); axial.add(earth);
const tex = new THREE.TextureLoader().load('landing/earth.png'); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
earth.add(new THREE.Mesh(new THREE.SphereGeometry(RE, 128, 96), new THREE.MeshStandardMaterial({ map: tex, roughness: .92 })));
const pos = (lon, lat, r) => { const ph = (90 - lat) * Math.PI / 180, th = (lon + 180) * Math.PI / 180;
  return new THREE.Vector3(-r * Math.sin(ph) * Math.cos(th), r * Math.cos(ph), r * Math.sin(ph) * Math.sin(th)); };
const cone = new THREE.ConeGeometry(.011, .038, 5); cone.translate(0, .017, 0);
const trees = new THREE.InstancedMesh(cone, new THREE.MeshStandardMaterial({ flatShading: true, roughness: .8 }), L.trees.length);
{ const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), col = new THREE.Color();
  L.trees.forEach(([lon, lat], i) => { const p = pos(lon, lat, RE), s = .7 + ((i * 37) % 10) / 14;
    q.setFromUnitVectors(up, p.clone().normalize()); m4.compose(p, q, new THREE.Vector3(s, s * (1 + (i % 3) * .2), s)); trees.setMatrixAt(i, m4);
    trees.setColorAt(i, col.setHSL(.37 + ((i * 13) % 10) / 120, .6, .28 + ((i * 7) % 10) / 80)); }); }
earth.add(trees);
const atm = new THREE.Mesh(new THREE.SphereGeometry(RE * 1.14, 64, 48), new THREE.ShaderMaterial({
  side: THREE.BackSide, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  vertexShader: 'varying vec3 n; varying vec3 v; void main(){ n = normalize(normalMatrix*normal); vec4 mv = modelViewMatrix*vec4(position,1.); v = normalize(-mv.xyz); gl_Position = projectionMatrix*mv; }',
  fragmentShader: 'varying vec3 n; varying vec3 v; void main(){ float f = pow(1. - abs(dot(n, v)), 2.4); float i = smoothstep(0., 1., 1.25 - f*1.05) * f; gl_FragColor = vec4(.35,.95,.72,1.) * i * 1.05; }',
}));
scene.add(atm);
{ const n = 1400, g = new THREE.BufferGeometry(), a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const v = new THREE.Vector3().randomDirection().multiplyScalar(30 + Math.random() * 40); a.set([v.x, v.y, v.z], i * 3); }
  g.setAttribute('position', new THREE.BufferAttribute(a, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: 0xcfe9dc, size: .09, transparent: true, opacity: .7 }))); }

// ---- Orbit: a true circle. Leaf position = M · R(cos θ, 0, sin θ), θ = ωt, where M is ONE fixed rotation:
// inclination INC = 30° about the line of nodes (unit vector in the equatorial plane at longitude NODE).
// No wobble, no radius change, no easing. Perspective makes the circle look like an ellipse; that is correct.
const R = 1.62, INC = THREE.MathUtils.degToRad(30), NODE = THREE.MathUtils.degToRad(29);
const PERIOD = 16;                        // seconds per orbit -> constant angular speed ω = 2π / PERIOD
const W = Math.PI * 2 / PERIOD;
const orbit = new THREE.Group(); scene.add(orbit);   // local orbit plane = XZ, centred on the Earth's centre (origin)
orbit.quaternion.setFromAxisAngle(new THREE.Vector3(Math.sin(NODE), 0, Math.cos(NODE)), INC);
// orbit line + trail as one thin tube, coloured by how far behind the leaf each point is (depth tested)
const N = 256, curve = new THREE.CatmullRomCurve3(Array.from({ length: N }, (_, i) => { const a = i / N * Math.PI * 2; return new THREE.Vector3(Math.cos(a) * R, 0, Math.sin(a) * R); }), true);
const tubeGeo = new THREE.TubeGeometry(curve, 512, .006, 6, true);
const trailMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, depthTest: true, blending: THREE.AdditiveBlending,
  uniforms: { uA: { value: 0 } },
  vertexShader: 'varying float th; void main(){ th = atan(position.z, position.x); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
  fragmentShader: `uniform float uA; varying float th; void main(){
    float d = mod(uA - th + 6.2831853, 6.2831853);           // angle behind the leaf
    float trail = exp(-d * 2.2) * step(0.0, d);
    float a = 0.16 + 0.84 * trail;
    gl_FragColor = vec4(mix(vec3(.35,.8,.62), vec3(.75,1.,.85), trail), a); }`,
});
orbit.add(new THREE.Mesh(tubeGeo, trailMat));
const leaf = makeLeaf(THREE, .38); orbit.add(leaf);
const spinAxis = new THREE.Vector3(.35, 1, .2).normalize();

let Wd = 0, Hd = 0, tOv = null;
function resize() {
  Wd = hero.clientWidth; Hd = hero.clientHeight; renderer.setSize(Wd, Hd, false); camera.aspect = Wd / Hd;
  const mobile = Wd < 860, dist = mobile ? 13.5 : 7.6;
  camera.position.set(0, dist * .16, dist); camera.lookAt(0, 0, 0);
  // move the globe up on screen without moving the camera (keeps the projection exact)
  camera.setViewOffset(Wd, Hd, 0, Hd * (mobile ? .16 : .1), Wd, Hd);
  camera.updateProjectionMatrix();
}
const t0 = performance.now(); let running = false;
const qSpin = new THREE.Quaternion(), qFl = new THREE.Quaternion(), e = new THREE.Euler();
function frame(now) {
  const t = tOv !== null ? tOv : FREEZE !== null ? +FREEZE : RM ? 3.2 : (now - t0) / 1000;
  earth.rotation.y = -1.9 + t * .045;
  const a = (t * W) % (Math.PI * 2);                     // constant angular speed
  leaf.position.set(Math.cos(a) * R, 0, Math.sin(a) * R);
  trailMat.uniforms.uA.value = Math.atan2(Math.sin(a), Math.cos(a));
  // tumble: steady spin about a tilted body axis + a gentle flutter
  qSpin.setFromAxisAngle(spinAxis, t * .9);
  qFl.setFromEuler(e.set(Math.sin(t * 2.1) * .35, 0, Math.sin(t * 1.3) * .25));
  leaf.quaternion.copy(qSpin).multiply(qFl);
  const p = Math.min(1, scrollY / Hd); canvas.style.opacity = String(1 - p * .7);
  renderer.render(scene, camera);
  if (running && !RM) requestAnimationFrame(frame);
}
window.__globe = { leafWorld: () => leaf.getWorldPosition(new THREE.Vector3()).toArray(), setTime: s => { tOv = s; frame(performance.now()); },
  leafScreen: () => { const v = leaf.getWorldPosition(new THREE.Vector3()), c = v.clone().project(camera), o = new THREE.Vector3().project(camera); return { z: v.distanceTo(camera.position) - camera.position.length(), x: c.x - o.x, y: (c.y - o.y) / camera.aspect }; } };
addEventListener('resize', () => { resize(); frame(performance.now()); });
new IntersectionObserver(([en]) => { const was = running; running = en.isIntersecting; if (running && !was && !RM) requestAnimationFrame(frame); }).observe(hero);
resize(); THREE.DefaultLoadingManager.onLoad = () => frame(performance.now()); frame(performance.now());
