// Forest OS hero globe: stylised Earth with low-poly trees and a leaf for a satellite.
import * as THREE from 'three';
const canvas = document.getElementById('globe'), hero = document.querySelector('.hero');
const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
const L = window.LANDING;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, .1, 200);

// lights
scene.add(new THREE.AmbientLight(0xa8e0c8, 1.15));
const sun = new THREE.DirectionalLight(0xfff4e0, 2.2); sun.position.set(-4, 2.5, 4); scene.add(sun);
const rim = new THREE.DirectionalLight(0x5eead4, 1.4); rim.position.set(4, -1, -3); scene.add(rim);

// earth
const world = new THREE.Group(); scene.add(world);
const tilt = new THREE.Group(); tilt.rotation.z = .32; tilt.rotation.x = .18; world.add(tilt);
const earth = new THREE.Group(); tilt.add(earth);
const tex = new THREE.TextureLoader().load('landing/earth.png'); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
earth.add(new THREE.Mesh(new THREE.SphereGeometry(1, 96, 64), new THREE.MeshStandardMaterial({ map: tex, roughness: .95, metalness: 0 })));

// trees: instanced low-poly cones standing on the land
const pos = (lon, lat, r) => { const ph = (90 - lat) * Math.PI / 180, th = (lon + 180) * Math.PI / 180;
  return new THREE.Vector3(-r * Math.sin(ph) * Math.cos(th), r * Math.cos(ph), r * Math.sin(ph) * Math.sin(th)); };
const cone = new THREE.ConeGeometry(.011, .038, 5); cone.translate(0, .017, 0);
const trees = new THREE.InstancedMesh(cone, new THREE.MeshStandardMaterial({ flatShading: true, roughness: .8 }), L.trees.length);
const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), col = new THREE.Color();
L.trees.forEach(([lon, lat], i) => {
  const p = pos(lon, lat, 1.0), s = .7 + ((i * 37) % 10) / 14;
  q.setFromUnitVectors(up, p.clone().normalize());
  m4.compose(p, q, new THREE.Vector3(s, s * (1 + (i % 3) * .2), s)); trees.setMatrixAt(i, m4);
  trees.setColorAt(i, col.setHSL(.37 + ((i * 13) % 10) / 120, .6, .28 + ((i * 7) % 10) / 80));
});
earth.add(trees);

// atmosphere glow (fresnel)
const atm = new THREE.Mesh(new THREE.SphereGeometry(1.16, 64, 48), new THREE.ShaderMaterial({
  side: THREE.BackSide, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  vertexShader: 'varying vec3 n; varying vec3 v; void main(){ n = normalize(normalMatrix*normal); vec4 mv = modelViewMatrix*vec4(position,1.); v = normalize(-mv.xyz); gl_Position = projectionMatrix*mv; }',
  fragmentShader: 'varying vec3 n; varying vec3 v; void main(){ float f = pow(1. - abs(dot(n, v)), 2.2); float i = smoothstep(0., 1., 1.25 - f*1.05) * f; gl_FragColor = vec4(.35,.95,.7,1.) * i * 1.1; }',
}));
world.add(atm);

// stars
{ const n = 1400, g = new THREE.BufferGeometry(), a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const v = new THREE.Vector3().randomDirection().multiplyScalar(30 + Math.random() * 40); a.set([v.x, v.y, v.z], i * 3); }
  g.setAttribute('position', new THREE.BufferAttribute(a, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: 0xcfe9dc, size: .09, sizeAttenuation: true, transparent: true, opacity: .7 }))); }

// the leaf satellite
const orbit = new THREE.Group(); orbit.rotation.x = 1.15; orbit.rotation.z = -.42; world.add(orbit);
const R = 1.5;
const shape = new THREE.Shape(); shape.moveTo(0, -1); shape.bezierCurveTo(.75, -.55, .7, .45, 0, 1); shape.bezierCurveTo(-.7, .45, -.75, -.55, 0, -1);
const leafGeo = new THREE.ShapeGeometry(shape, 12); leafGeo.scale(.13, .18, .13);
const leaf = new THREE.Group();
const leafMesh = new THREE.Mesh(leafGeo, new THREE.MeshStandardMaterial({ color: 0xa7f3c4, emissive: 0x34d399, emissiveIntensity: 1.1, side: THREE.DoubleSide, roughness: .5 }));
const rib = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, -.2, .002), new THREE.Vector3(0, .16, .002)]), new THREE.LineBasicMaterial({ color: 0x14532d }));
leaf.add(leafMesh, rib); orbit.add(leaf);
// glow sprite
const gc = document.createElement('canvas'); gc.width = gc.height = 128; const gx = gc.getContext('2d');
const gr = gx.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(160,255,200,.9)'); gr.addColorStop(.3, 'rgba(80,230,150,.35)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
gx.fillStyle = gr; gx.fillRect(0, 0, 128, 128);
const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(gc), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
glow.scale.setScalar(.75); orbit.add(glow);
// faint orbit ring + trail
const ringPts = []; for (let i = 0; i <= 128; i++) { const a = i / 128 * Math.PI * 2; ringPts.push(new THREE.Vector3(Math.cos(a) * R, 0, Math.sin(a) * R)); }
orbit.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ringPts), new THREE.LineBasicMaterial({ color: 0x7ef0a6, transparent: true, opacity: .08 })));
const TN = 70, trailGeo = new THREE.BufferGeometry(), tp = new Float32Array(TN * 3), tc = new Float32Array(TN * 3);
trailGeo.setAttribute('position', new THREE.BufferAttribute(tp, 3)); trailGeo.setAttribute('color', new THREE.BufferAttribute(tc, 3));
orbit.add(new THREE.Line(trailGeo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })));

let W = 0, H = 0;
function resize() {
  W = hero.clientWidth; H = hero.clientHeight; renderer.setSize(W, H, false); camera.aspect = W / H;
  const mobile = W < 860;
  camera.position.set(0, 0, mobile ? 10.5 : 7.4); camera.updateProjectionMatrix();
  world.position.set(0, mobile ? 1.25 : .7, 0);
  world.scale.setScalar(mobile ? Math.min(1.05, W / 430) : 1);
}
const t0 = performance.now(); let running = true;
function frame(now) {
  const t = RM ? 4 : (now - t0) / 1000;
  earth.rotation.y = -1.9 + t * .05;
  const a = t * .55; leaf.position.set(Math.cos(a) * R, 0, Math.sin(a) * R); glow.position.copy(leaf.position);
  leaf.lookAt(camera.position); leaf.rotateZ(-a * .5 + Math.sin(t * 1.7) * .35); leaf.rotateX(Math.sin(t * 2.2) * .45);
  for (let i = 0; i < TN; i++) { const b = a - i * .022, f = Math.pow(1 - i / TN, 1.6);
    tp.set([Math.cos(b) * R, 0, Math.sin(b) * R], i * 3); tc.set([.45 * f, .95 * f, .65 * f], i * 3); }
  trailGeo.attributes.position.needsUpdate = trailGeo.attributes.color.needsUpdate = true;
  // gentle parallax as the hero scrolls away
  const p = Math.min(1, scrollY / H); world.rotation.x = p * .35; canvas.style.opacity = String(1 - p * .7);
  renderer.render(scene, camera);
  if (running && !RM) requestAnimationFrame(frame);
}
addEventListener('resize', () => { resize(); if (RM) frame(performance.now()); });
new IntersectionObserver(([e]) => { const was = running; running = e.isIntersecting; if (running && !was && !RM) requestAnimationFrame(frame); }).observe(hero);
resize(); tex.onUpdate = null;
THREE.DefaultLoadingManager.onLoad = () => RM && frame(performance.now());
requestAnimationFrame(frame);
