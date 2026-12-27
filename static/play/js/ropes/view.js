/* Knot Alone: the tray, the ropes and the screws in 3D. sim.js says where they
   are; tray.js takes the fingers. */
function ropeView(THREE, canvas) {
  'use strict';
  const S = window.RopeSim, W = S.W, H = S.H, R = S.R, calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const gl = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFSoftShadowMap;
  gl.toneMapping = THREE.NeutralToneMapping; gl.toneMappingExposure = 1;
  const scene = new THREE.Scene(); scene.background = new THREE.Color('#1d0c42');
  const cam = new THREE.PerspectiveCamera(19, W / H, 100, 900);
  // sim (x right, y down, z up) to world (x right, z towards you, y up)
  const at = (x, y, z) => [x - W / 2, z, y - H / 2];
  cam.position.set(0, 416, 76); cam.lookAt(0, 0, 0.5);
  const sun = new THREE.DirectionalLight('#fff4e0', 2.5); sun.position.set(-55, 130, -60); sun.castShadow = true;
  Object.assign(sun.shadow.camera, { left: -78, right: 78, top: 82, bottom: -82, near: 20, far: 320 });
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 5; sun.shadow.bias = -0.0008; sun.shadow.normalBias = 0.35;
  scene.add(sun, new THREE.HemisphereLight('#efe6ff', '#4a2a8c', 1.1));
  const rimLight = new THREE.DirectionalLight('#c9b3ff', 0.7); rimLight.position.set(70, 60, 80); scene.add(rimLight);

  // a soft room for the glossy parts to reflect
  function room() { const c = document.createElement('canvas'); c.width = 256; c.height = 128; const g = c.getContext('2d'), f = g.createLinearGradient(0, 0, 0, 128);
    f.addColorStop(0, '#fff'); f.addColorStop(0.45, '#b9a2ee'); f.addColorStop(1, '#2a1458'); g.fillStyle = f; g.fillRect(0, 0, 256, 128);
    g.fillStyle = '#fff'; g.fillRect(40, 8, 70, 34); g.fillRect(170, 14, 40, 24);
    const t = new THREE.CanvasTexture(c); t.mapping = THREE.EquirectangularReflectionMapping; t.colorSpace = THREE.SRGBColorSpace;
    const p = new THREE.PMREMGenerator(gl); scene.environment = p.fromEquirectangular(t).texture; scene.environmentIntensity = 0.55; }
  room();

  // tray
  const round = (w, h, r) => { const s = new THREE.Shape(); s.moveTo(-w + r, -h); s.lineTo(w - r, -h); s.absarc(w - r, -h + r, r, -Math.PI / 2, 0); s.lineTo(w, h - r); s.absarc(w - r, h - r, r, 0, Math.PI / 2); s.lineTo(-w + r, h); s.absarc(-w + r, h - r, r, Math.PI / 2, Math.PI); s.lineTo(-w, -h + r); s.absarc(-w + r, -h + r, r, Math.PI, Math.PI * 1.5); return s; };
  const base = new THREE.Mesh(new THREE.ShapeGeometry(round(W / 2 + 1, H / 2 + 1, 8), 12), new THREE.MeshStandardMaterial({ color: '#5b32b4', roughness: 0.9 }));
  base.rotation.x = -Math.PI / 2; base.receiveShadow = true; scene.add(base);
  { const o = round(W / 2 + 4, H / 2 + 4, 11); o.holes.push(round(W / 2, H / 2, 8));
    const g = new THREE.ExtrudeGeometry(o, { depth: 3.2, bevelEnabled: true, bevelSize: 1, bevelThickness: 1, bevelSegments: 4, curveSegments: 12 });
    const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#7747d6', roughness: 0.4 })); m.rotation.x = -Math.PI / 2; m.castShadow = m.receiveShadow = true; scene.add(m); }

  // braid: three strands twisted together, as a height map
  const braid = (() => { const w = 96, h = 96, hs = new Float32Array(w * h), c = document.createElement('canvas'), n = document.createElement('canvas'); c.width = n.width = w; c.height = n.height = h;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const f = (x / w * 3 + y / h) % 1, d = Math.abs(f - 0.5) * 2; hs[y * w + x] = Math.sqrt(Math.max(0, 1 - d * d)) + 0.05 * Math.sin((x / w * 3 - y / h * 2) * 6.283 * 3); }
    const a = c.getContext('2d'), b = n.getContext('2d'), A = a.createImageData(w, h), B = b.createImageData(w, h), g = (x, y) => hs[((y + h) % h) * w + (x + w) % w];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4, v = 0.36 + 0.64 * Math.min(1, g(x, y) * 1.15), sx = (g(x - 1, y) - g(x + 1, y)) * 3.6, sy = (g(x, y - 1) - g(x, y + 1)) * 3.6, l = Math.hypot(sx, sy, 1);
      A.data[i] = A.data[i + 1] = A.data[i + 2] = 255 * v; A.data[i + 3] = 255; B.data[i] = 127.5 + 127.5 * sx / l; B.data[i + 1] = 127.5 - 127.5 * sy / l; B.data[i + 2] = 127.5 + 127.5 / l; B.data[i + 3] = 255; }
    a.putImageData(A, 0, 0); b.putImageData(B, 0, 0);
    return [c, n].map((k, i) => { const t = new THREE.CanvasTexture(k); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; if (!i) t.colorSpace = THREE.SRGBColorSpace; return t; }); })();

  const SIDES = 12, FINE = 3, TWIST = 7.2, group = new THREE.Group(); scene.add(group);
  let ropes = [], sim = null;
  const ballG = new THREE.SphereGeometry(3.05, 28, 20), headG = new THREE.CylinderGeometry(3.5, 3.9, 2.2, 32), slotG = new THREE.BoxGeometry(4.6, 0.5, 0.95), ringG = new THREE.TorusGeometry(3.9, 0.85, 12, 36);
  const steel = new THREE.MeshStandardMaterial({ color: '#d9d6e6', metalness: 0.85, roughness: 0.28 }), dark = new THREE.MeshStandardMaterial({ color: '#453b63', roughness: 0.6 });

  /** A letter on a ball, so that a colour is never the only sign of whose rope it is. */
  function letter(text) {
    const c = document.createElement('canvas'); c.width = c.height = 96; const g = c.getContext('2d');
    g.beginPath(); g.arc(48, 48, 46, 0, 7); g.fillStyle = '#fff'; g.fill();
    g.font = '900 66px Nunito, ui-rounded, system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#1d0c42'; g.fillText(text, 48, 52);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    const m = new THREE.Mesh(new THREE.CircleGeometry(2.3, 28), new THREE.MeshBasicMaterial({ map: t, transparent: true, toneMapped: false }));
    m.rotation.x = -Math.PI / 2; m.position.y = 3.15; m.userData = { own: true, mat: true }; return m; }

  /** colours: one for each rope. letters: what to write on its ball, or ''. */
  function build(s, colours, letters) {
    sim = s; group.traverse(o => { if (o.userData.own) o.geometry.dispose(); if (o.userData.mat) { if (o.material.map && o.material.map !== braid[0]) o.material.map.dispose(); o.material.dispose(); } }); group.clear();
    ropes = sim.ropes.map((r, i) => {
      const rings = (r.n - 1) * FINE + 1, g = new THREE.BufferGeometry(), count = rings * (SIDES + 1), pos = new Float32Array(count * 3), nor = new Float32Array(count * 3), uv = new Float32Array(count * 2), idx = [];
      for (let a = 0; a < rings - 1; a++) for (let b = 0; b < SIDES; b++) { const p = a * (SIDES + 1) + b, q = p + SIDES + 1; idx.push(p, p + 1, q, q, p + 1, q + 1); }
      g.setIndex(idx); [['position', pos, 3], ['normal', nor, 3], ['uv', uv, 2]].forEach(([n, a, k]) => { const t = new THREE.BufferAttribute(a, k); t.setUsage(THREE.DynamicDrawUsage); g.setAttribute(n, t); });
      const mat = new THREE.MeshStandardMaterial({ color: colours[i], map: braid[0], normalMap: braid[1], roughness: 0.62, emissive: '#ffd977', emissiveIntensity: 0 });
      const mesh = new THREE.Mesh(g, mat); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; mesh.userData = { own: true, mat: true }; group.add(mesh);
      const plastic = new THREE.MeshPhysicalMaterial({ color: colours[i], roughness: 0.22, clearcoat: 1, clearcoatRoughness: 0.12, emissive: '#ffd977', emissiveIntensity: 0 });
      const ends = r.screws.map((screwed, e) => { const k = new THREE.Group();
        if (screwed) { const head = new THREE.Mesh(headG, steel), a = new THREE.Mesh(slotG, dark), b = new THREE.Mesh(slotG, dark), ring = new THREE.Mesh(ringG, plastic); head.position.y = 3.4; a.position.y = b.position.y = 4.4; a.rotation.y = 0.5 + i; b.rotation.y = a.rotation.y + Math.PI / 2; ring.rotation.x = Math.PI / 2; ring.position.y = 1.4; k.add(head, a, b, ring); }
        else k.add(new THREE.Mesh(ballG, plastic));
        const written = !screwed && letters && letters[i] ? letter(letters[i]) : null;
        k.children.forEach(m => { m.castShadow = m.receiveShadow = true; }); if (written) k.add(written); group.add(k); return k; });
      return { r, i, mesh, mat, plastic, ends, pos, nor, uv, rings, g, keep: 1, glow: 0, want: 0 }; });
    draw(true); }

  // a smooth line through a rope's points
  const line = new Float32Array(3 * 600);
  function shape(o) {
    const r = o.r, x = sim.x, y = sim.y, z = sim.z, n = r.n; let m = 0;
    for (let k = 0; k < n - 1; k++) { const a = r.at + Math.max(0, k - 1), b = r.at + k, c = b + 1, d = r.at + Math.min(n - 1, k + 2);
      for (let f = 0; f < FINE; f++) { const t = f / FINE, t2 = t * t, t3 = t2 * t, p = -0.5 * t3 + t2 - 0.5 * t, q = 1.5 * t3 - 2.5 * t2 + 1, s = -1.5 * t3 + 2 * t2 + 0.5 * t, u = 0.5 * t3 - 0.5 * t2;
        line[m++] = x[a] * p + x[b] * q + x[c] * s + x[d] * u - W / 2; line[m++] = z[a] * p + z[b] * q + z[c] * s + z[d] * u; line[m++] = y[a] * p + y[b] * q + y[c] * s + y[d] * u - H / 2; } }
    const l = r.at + n - 1; line[m++] = x[l] - W / 2; line[m++] = z[l]; line[m++] = y[l] - H / 2;
    // winding in: the loose end runs back along the rope to its screw
    const N = o.rings, first = r.screws[0], cut = (N - 1) * o.keep; let ux = 0, uy = 1, uz = 0, len = 0;
    const get = (i, c) => { const v = first ? Math.min(i, cut) : Math.max(i, N - 1 - cut), a = Math.floor(v), b = Math.min(N - 1, a + 1); return line[a * 3 + c] + (line[b * 3 + c] - line[a * 3 + c]) * (v - a); };
    let v = 0;
    for (let i = 0; i < N; i++) {
      const px = get(i, 0), py = get(i, 1), pz = get(i, 2); let tx = get(Math.min(N - 1, i + 1), 0) - get(Math.max(0, i - 1), 0), ty = get(Math.min(N - 1, i + 1), 1) - get(Math.max(0, i - 1), 1), tz = get(Math.min(N - 1, i + 1), 2) - get(Math.max(0, i - 1), 2), l = Math.hypot(tx, ty, tz);
      if (l < 1e-5) { tx = 1; ty = tz = 0; l = 1; } tx /= l; ty /= l; tz /= l;
      const dot = ux * tx + uy * ty + uz * tz; ux -= tx * dot; uy -= ty * dot; uz -= tz * dot; l = Math.hypot(ux, uy, uz) || 1; ux /= l; uy /= l; uz /= l;
      const bx = ty * uz - tz * uy, by = tz * ux - tx * uz, bz = tx * uy - ty * ux;
      if (i) v += Math.hypot(px - get(i - 1, 0), py - get(i - 1, 1), pz - get(i - 1, 2));
      for (let s = 0; s <= SIDES; s++) { const a = s / SIDES * 6.28319, c = Math.cos(a), d = Math.sin(a), nx = ux * c + bx * d, ny = uy * c + by * d, nz = uz * c + bz * d, q = (i * (SIDES + 1) + s) * 3, w = (q / 3) * 2;
        o.pos[q] = px + nx * R; o.pos[q + 1] = py + ny * R; o.pos[q + 2] = pz + nz * R; o.nor[q] = nx; o.nor[q + 1] = ny; o.nor[q + 2] = nz; o.uv[w] = s / SIDES; o.uv[w + 1] = v / TWIST; } }
    for (const k of ['position', 'normal', 'uv']) o.g.attributes[k].needsUpdate = true;
    o.ends.forEach((k, e) => { const i = e ? N - 1 : 0; k.position.set(get(i, 0), r.screws[e] ? 0 : get(i, 1) + 0.5, get(i, 2)); if (!r.screws[e]) k.visible = o.keep > 0.02; }); }

  let dirty = true;
  /** Draws a frame. Says whether something is still moving on its own. */
  function draw(moved) {
    let busy = false;
    for (const o of ropes) {
      if (o.r.gone && o.keep > 0) { o.keep = calm ? 0 : Math.max(0, o.keep - 0.035 - (1 - o.keep) * 0.05); busy = true; moved = true; }
      if (!o.r.gone && o.keep < 1) { o.keep = 1; moved = true; }
      const want = o.r.gone ? 0.55 : o.want; if (Math.abs(want - o.glow) > 0.01) { o.glow += (want - o.glow) * 0.25; busy = true; dirty = true; }
      o.mat.emissiveIntensity = o.glow * 0.5; o.plastic.emissiveIntensity = o.glow * 0.35; o.mesh.visible = o.keep > 0;
    }
    if (moved) { ropes.forEach(o => { if (o.keep > 0) shape(o); }); dirty = true; }
    if (dirty) { gl.render(scene, cam); dirty = false; }
    return busy; }
  function size() { const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; gl.setPixelRatio(Math.min(2.5, devicePixelRatio || 1)); gl.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true; draw(false); }
  const ray = new THREE.Raycaster(), v2 = new THREE.Vector2(), plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -R * 1.6), hit = new THREE.Vector3();
  /** Where on the tray a finger is. */
  function spot(cx, cy) { const b = canvas.getBoundingClientRect(); v2.set((cx - b.left) / b.width * 2 - 1, 1 - (cy - b.top) / b.height * 2); ray.setFromCamera(v2, cam); ray.ray.intersectPlane(plane, hit); return [hit.x + W / 2, hit.z + H / 2]; }
  /** And the other way: where on the screen a place on the tray is, in parts of the canvas. */
  function screen(x, y) { hit.set(x - W / 2, R, y - H / 2).project(cam); return [(hit.x + 1) / 2, (1 - hit.y) / 2]; }
  return { build, draw, size, spot, screen, again: () => { room(); dirty = true; }, end: () => { gl.dispose(); gl.forceContextLoss(); }, glow: (i, on) => { ropes[i].want = on ? 1 : 0; } };
}
