// 3D model of the Kinéis KIM1 Arduino shield (v2) stacked on an Arduino Uno, with the 401 MHz stick antenna.
// Proportions from the public spec (shield 85 x 55.6 x 18 mm, Uno 68.6 x 53.4 mm, KIM1 module ~30 x 20 mm)
// and public photos (disk91.com, 2021). Approximate: a model, not CAD.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const el = document.getElementById('kit');
const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || new URLSearchParams(location.search).get('t') !== null;
const renderer = new THREE.WebGLRenderer({ canvas: el, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, .1, 100);
scene.add(new THREE.HemisphereLight(0xe6f4ee, 0x1a2420, 1.1));
const key = new THREE.DirectionalLight(0xffffff, 2.4); key.position.set(4, 7, 5); scene.add(key);
const fill = new THREE.DirectionalLight(0x7fe3d0, 1.1); fill.position.set(-6, 2, -3); scene.add(fill);
const mm = v => v / 10;                                     // 1 unit = 1 cm
const M = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: .55, metalness: 0, ...o });
const box = (w, h, d, mat, x = 0, y = 0, z = 0, parent = kit) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat); m.position.set(x, y, z); parent.add(m); return m; };
const kit = new THREE.Group(); scene.add(kit);
const label = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; };

// Arduino Uno (blue), bottom
const UNO_W = mm(68.6), UNO_D = mm(53.4), T = mm(1.6);
const uno = new THREE.Group(); kit.add(uno);
box(UNO_W, T, UNO_D, M(0x1b6fb5, { roughness: .45 }), 0, 0, 0, uno);
box(mm(16), mm(11), mm(12), M(0xc9ced4, { metalness: .8, roughness: .3 }), -UNO_W / 2 + mm(6), T / 2 + mm(5.5), -mm(14), uno);   // USB-B
box(mm(13), mm(11), mm(9), M(0x111111), -UNO_W / 2 + mm(4.5), T / 2 + mm(5.5), mm(17), uno);                                       // DC jack
box(mm(35), mm(3.5), mm(8), M(0x1a1a1a, { roughness: .35 }), mm(8), T / 2 + mm(1.8), mm(10), uno);                                // ATmega328 DIP
for (let i = 0; i < 4; i++) { const m = new THREE.Mesh(new THREE.CylinderGeometry(mm(1.6), mm(1.6), T * 1.02, 16), M(0xd9c27a, { metalness: .9, roughness: .3 })); m.position.set((i % 2 ? 1 : -1) * mm(30), 0, (i < 2 ? 1 : -1) * mm(22)); uno.add(m); }

// KIM1 shield (green), stacked 11 mm above on header pins
const SH_W = mm(85), SH_D = mm(55.6), LIFT = mm(12.5);
const sh = new THREE.Group(); sh.position.set(mm(5), LIFT, 0); kit.add(sh);
const pcbTex = label(1024, 670, (x, w, h) => {
  x.fillStyle = '#1f7a3a'; x.fillRect(0, 0, w, h);
  x.strokeStyle = 'rgba(160,220,150,.18)'; x.lineWidth = 3;
  for (let i = 0; i < 40; i++) { x.beginPath(); const y = 40 + i * 15; x.moveTo(500, y); x.lineTo(620 + (i % 5) * 30, y + 20); x.lineTo(980, y + 20); x.stroke(); }
  x.fillStyle = '#e8efe6'; x.font = '600 26px Inter, sans-serif';
  x.save(); x.translate(640, 120); x.rotate(Math.PI / 2); x.fillText('KIM1 Arduino V2', 0, 0); x.restore();
  ['SCL', 'SDA', 'AREF', 'GND', '13', '12', '11', '10'].forEach((s, i) => x.fillText(s, 880, 70 + i * 34));
  ['IOref', 'Rst', '3V3', '5V', 'GND', 'GND', 'VIN'].forEach((s, i) => x.fillText(s, 70, 330 + i * 30));
  x.fillStyle = '#d8e6d2'; x.font = '700 30px Inter'; x.fillText('kinéis', 150, 600);
  x.fillStyle = 'rgba(230,200,120,.9)'; for (const [cx, cy] of [[40, 40], [984, 40], [40, 630], [984, 630]]) { x.beginPath(); x.arc(cx, cy, 16, 0, 7); x.fill(); }
});
const pcbMat = [M(0x1a6a32), M(0x1a6a32), new THREE.MeshStandardMaterial({ map: pcbTex, roughness: .5 }), M(0x15592a), M(0x1a6a32), M(0x1a6a32)];
const pcb = new THREE.Mesh(new THREE.BoxGeometry(SH_W, T, SH_D), pcbMat); sh.add(pcb);
// KIM1 module: shielded silver can with label
const kimTex = label(600, 400, (x, w, h) => {
  const g = x.createLinearGradient(0, 0, w, h); g.addColorStop(0, '#dfe3e6'); g.addColorStop(1, '#b9bfc4'); x.fillStyle = g; x.fillRect(0, 0, w, h);
  x.fillStyle = '#f4f6f7'; x.fillRect(30, 30, w - 60, h - 60);
  x.fillStyle = '#222'; x.font = '700 64px Inter'; x.fillText('CE', 60, 120);
  x.font = '700 86px Inter'; x.fillText('kinéis', 300, 300);
  x.font = '500 30px JetBrains Mono, monospace'; x.fillText('S/N: KIM1', 60, 230); x.fillText('IDD: 217538', 60, 275);
  x.fillStyle = '#333'; for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) if ((i * 7 + j * 3) % 5 < 2) x.fillRect(60 + i * 12, 300 + j * 10, 11, 9);
});
const kimMat = [M(0xaeb4b8, { metalness: .85, roughness: .3 }), M(0xaeb4b8, { metalness: .85, roughness: .3 }), new THREE.MeshStandardMaterial({ map: kimTex, roughness: .35, metalness: .2 }),
  M(0xaeb4b8), M(0xaeb4b8, { metalness: .85, roughness: .3 }), M(0xaeb4b8, { metalness: .85, roughness: .3 })];
const kim = new THREE.Mesh(new THREE.BoxGeometry(mm(30), mm(3.2), mm(20)), kimMat); kim.position.set(-mm(14), T / 2 + mm(1.6), -mm(4)); kim.rotation.y = Math.PI / 2; sh.add(kim);
// female headers along both long edges
const hdr = M(0x141414, { roughness: .7 });
box(mm(52), mm(8.5), mm(2.6), hdr, mm(5), T / 2 + mm(4.25), -SH_D / 2 + mm(3), sh);
box(mm(52), mm(8.5), mm(2.6), hdr, mm(5), T / 2 + mm(4.25), SH_D / 2 - mm(3), sh);
// 2x5 debug header, blue jumpers, micro-USB, white JST
box(mm(13), mm(9), mm(6), hdr, mm(26), T / 2 + mm(4.5), -mm(12), sh);
const blue = M(0x1d4ed8, { roughness: .4 });
[[mm(18), mm(14)], [mm(22), mm(14)], [mm(26), mm(14)], [mm(-2), mm(18)], [mm(10), mm(4)]].forEach(([x, z]) => box(mm(2.6), mm(6), mm(5), blue, x, T / 2 + mm(3), z, sh));
box(mm(8), mm(3), mm(6), M(0xc9ced4, { metalness: .8, roughness: .3 }), -mm(4), T / 2 + mm(1.5), SH_D / 2 - mm(4), sh);
box(mm(8), mm(6), mm(5), M(0xf1f1ec, { roughness: .6 }), -mm(20), T / 2 + mm(3), SH_D / 2 - mm(3.5), sh);
// LED + a few SMD parts
box(mm(2), mm(1), mm(1.2), M(0xff3b30, { emissive: 0xff2a20, emissiveIntensity: 2 }), mm(14), T / 2 + mm(.5), -mm(3), sh);
for (let i = 0; i < 14; i++) box(mm(2), mm(.8), mm(1.2), M(i % 3 ? 0x2b2b2b : 0xb08d57), mm(4 + (i % 5) * 4), T / 2 + mm(.4), mm(-6 + Math.floor(i / 5) * 5), sh);
// header pins joining the boards
for (let i = 0; i < 2; i++) box(mm(48), LIFT - T, mm(.8), M(0xd4af37, { metalness: .9, roughness: .25 }), mm(2), -LIFT / 2 + T / 2, (i ? 1 : -1) * mm(24), sh);
// SMA connector (gold, right angle) + 401 MHz stick antenna
const gold = M(0xd4af37, { metalness: 1, roughness: .25 });
const sma = new THREE.Group(); sma.position.set(-mm(14), T / 2 + mm(4), -SH_D / 2 - mm(2)); sh.add(sma);
box(mm(7), mm(7), mm(7), gold, 0, 0, mm(1), sma);
const bar = new THREE.Mesh(new THREE.CylinderGeometry(mm(3.2), mm(3.2), mm(9), 24), gold); bar.rotation.x = Math.PI / 2; bar.position.z = -mm(6); sma.add(bar);
const ant = new THREE.Group(); ant.position.set(0, 0, -mm(10)); sma.add(ant);
const hinge = new THREE.Mesh(new THREE.CylinderGeometry(mm(4.2), mm(4.2), mm(10), 24), M(0x16181a, { roughness: .5 })); hinge.rotation.x = Math.PI / 2; ant.add(hinge);
const whip = new THREE.Mesh(new THREE.CylinderGeometry(mm(3.2), mm(4.6), mm(150), 24), M(0x1b1d20, { roughness: .6 })); whip.position.y = mm(75); ant.add(whip);
const cap = new THREE.Mesh(new THREE.SphereGeometry(mm(3.2), 16, 12), M(0x1b1d20)); cap.position.y = mm(150); ant.add(cap);
ant.rotation.x = -.12;
kit.position.y = -mm(5); kit.rotation.y = -.5;
{ const sc = label(256, 256, (x, w, h) => { const g = x.createRadialGradient(128, 128, 10, 128, 128, 128); g.addColorStop(0, 'rgba(0,0,0,.55)'); g.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = g; x.fillRect(0, 0, w, h); });
  const sh = new THREE.Mesh(new THREE.PlaneGeometry(mm(130), mm(100)), new THREE.MeshBasicMaterial({ map: sc, transparent: true, depthWrite: false }));
  sh.rotation.x = -Math.PI / 2; sh.position.y = -mm(6); scene.add(sh); }

const controls = new OrbitControls(cam, el); controls.enableDamping = true; controls.enablePan = false; controls.enableZoom = false;
controls.autoRotate = !RM; controls.autoRotateSpeed = 1.2; controls.target.set(0, mm(26), 0);
function size() { const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h, false); cam.aspect = w / h;
  const d = w < 500 ? 25 : 20.5; cam.position.set(mm(d * 6), mm(d * 4.2), mm(d * 6.5)); cam.updateProjectionMatrix(); controls.update(); }
let on = false;
function loop() { controls.update(); renderer.render(scene, cam); if (on && !RM) requestAnimationFrame(loop); }
new IntersectionObserver(([e]) => { const was = on; on = e.isIntersecting; if (on && !was) requestAnimationFrame(loop); }).observe(el);
controls.addEventListener('change', () => { if (!on || RM) renderer.render(scene, cam); });
addEventListener('resize', () => { size(); loop(); }); size(); loop();
