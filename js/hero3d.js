/* 사천교회 — 첫 화면 3D 예배당 (Three.js r159, classic build)
   붉은 벽돌 예배당, 은빛 첨탑 종탑, 철골 십자가탑, 빛나는 스테인드글라스.
   카메라가 천천히 돌고, 마우스와 스크롤에 따라 살짝 움직입니다.
   WebGL이 없으면 .no3d 가 붙어 사진(img/church.jpg)이 대신 보입니다. */
(function () {
  'use strict';
  var hero = document.querySelector('.hero');
  var canvas = document.getElementById('hero3d');
  if (!hero || !canvas || typeof THREE === 'undefined') { if (hero) hero.classList.add('no3d'); return; }
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)');

  var renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (e) { hero.classList.add('no3d'); return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  var scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xc99a7a, 40, 120);
  var camera = new THREE.PerspectiveCamera(32, 1, 0.1, 400);

  /* 금속 반사용 하늘빛 환경 */
  (function () {
    var env = new THREE.Scene();
    env.add(new THREE.Mesh(new THREE.BoxGeometry(20, 12, 20), new THREE.MeshBasicMaterial({ color: 0x4a4458, side: THREE.BackSide })));
    function panel(w, h, x, y, z, c, k) {
      var p = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k) }));
      p.position.set(x, y, z); p.lookAt(0, 0, 0); env.add(p);
    }
    panel(14, 3, 0, 5.8, 0, 0xdfe6ff, 2.6);
    panel(7, 5, -9.5, 2, -4, 0xffc890, 4.5);
    panel(6, 4, 9.5, 1, 4, 0xffffff, 1.4);
    var pm = new THREE.PMREMGenerator(renderer);
    scene.environment = pm.fromScene(env, 0.04).texture; pm.dispose();
  })();

  /* ---------- 질감: 벽돌 ---------- */
  function brickTexture() {
    var c = document.createElement('canvas'); c.width = 256; c.height = 256;
    var g = c.getContext('2d');
    g.fillStyle = '#5a2a1f'; g.fillRect(0, 0, 256, 256);
    var rows = 16, bw = 32, bh = 256 / rows;
    for (var r = 0; r < rows; r++) {
      for (var i = -1; i < 9; i++) {
        var x = i * bw + (r % 2 ? bw / 2 : 0);
        var t = 0.82 + Math.random() * 0.3;
        g.fillStyle = 'rgb(' + Math.round(150 * t) + ',' + Math.round(62 * t) + ',' + Math.round(44 * t) + ')';
        g.fillRect(x + 1, r * bh + 1, bw - 2, bh - 2);
      }
    }
    var tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.anisotropy = 4;
    return tex;
  }
  function glowTexture() {
    var c = document.createElement('canvas'); c.width = c.height = 128;
    var g = c.getContext('2d');
    var gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(255,236,190,1)'); gr.addColorStop(0.25, 'rgba(255,210,140,.55)'); gr.addColorStop(1, 'rgba(255,200,120,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  }
  function glassTexture() {
    var c = document.createElement('canvas'); c.width = 128; c.height = 256;
    var g = c.getContext('2d'), cols = ['#ffb347', '#ff7a3c', '#ffd36e', '#d9462e', '#7fb4ff', '#ffe39a', '#ff9f4a'];
    for (var y = 0; y < 256; y += 22) for (var x = 0; x < 128; x += 26) {
      g.fillStyle = cols[(x / 26 + y / 22 * 3) % cols.length | 0]; g.fillRect(x, y, 26, 22);
    }
    g.strokeStyle = '#2a1608'; g.lineWidth = 3;
    for (y = 0; y <= 256; y += 22) { g.beginPath(); g.moveTo(0, y); g.lineTo(128, y); g.stroke(); }
    for (x = 0; x <= 128; x += 26) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 256); g.stroke(); }
    var t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  }
  var brickTex = brickTexture(), stainTex = glassTexture();
  function brickMat(rx, ry) {
    var t = brickTex.clone(); t.needsUpdate = true; t.repeat.set(rx, ry);
    return new THREE.MeshStandardMaterial({ map: t, roughness: 0.92, metalness: 0 });
  }

  /* ---------- 재질 ---------- */
  var roofMat = new THREE.MeshStandardMaterial({ color: 0xc8662f, roughness: 0.7 });
  var trimMat = new THREE.MeshStandardMaterial({ color: 0x6e3023, roughness: 0.85 });
  var spireMat = new THREE.MeshStandardMaterial({ color: 0xe8ebee, metalness: 0.8, roughness: 0.3, envMapIntensity: 1.4 });
  var latticeMat = new THREE.LineBasicMaterial({ color: 0x2b2623 });
  var crossMat = new THREE.MeshStandardMaterial({ color: 0xffd27a, emissive: 0xffc35a, emissiveIntensity: 0, metalness: 0.5, roughness: 0.3 });
  var glassMat = new THREE.MeshStandardMaterial({ color: 0x3a2410, map: stainTex, emissiveMap: stainTex, emissive: 0xffffff, emissiveIntensity: 0, roughness: 0.4, side: THREE.DoubleSide });
  var dimGlassMat = new THREE.MeshStandardMaterial({ color: 0x2a2a30, emissive: 0xffb46a, emissiveIntensity: 0, roughness: 0.4, side: THREE.DoubleSide });
  var groundMat = new THREE.MeshStandardMaterial({ color: 0x2f3f2a, roughness: 1 });
  var treeMat = new THREE.MeshStandardMaterial({ color: 0x2f5a35, roughness: 0.9, flatShading: true });
  var mountMat = new THREE.MeshStandardMaterial({ color: 0x5d6a7c, roughness: 1, flatShading: true });

  function add(mesh, x, y, z, cast) {
    mesh.position.set(x, y, z);
    if (cast !== false) { mesh.castShadow = true; mesh.receiveShadow = true; }
    church.add(mesh); return mesh;
  }
  var church = new THREE.Group();
  scene.add(church);

  /* ---------- 땅, 산, 나무 ---------- */
  var ground = new THREE.Mesh(new THREE.CircleGeometry(300, 48), groundMat);
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
  [[-70, -95, 34, 16], [-20, -110, 42, 20], [40, -100, 36, 15], [85, -90, 30, 12], [-110, -80, 30, 11], [120, -120, 44, 18]].forEach(function (m) {
    var mesh = new THREE.Mesh(new THREE.ConeGeometry(m[2], m[3], 6, 1), mountMat);
    mesh.position.set(m[0], m[3] / 2 - 0.5, m[1]); mesh.rotation.y = m[0]; scene.add(mesh);
  });
  [[-9, 5], [-11.5, 1], [10, 6], [12.5, 0], [-8, -12], [9, -13], [-13, -6], [14, -7]].forEach(function (p, i) {
    var h = 3 + (i % 3);
    var t = new THREE.Mesh(new THREE.ConeGeometry(1.3 + (i % 2) * 0.4, h, 7), treeMat);
    t.position.set(p[0], h / 2, p[1]); t.castShadow = true; scene.add(t);
  });

  /* ---------- 본당 (박공 지붕) ---------- */
  var W = 3.2, WALL = 5, PEAK = 7.5, D = 9;
  var prof = new THREE.Shape();
  prof.moveTo(-W, 0); prof.lineTo(W, 0); prof.lineTo(W, WALL); prof.lineTo(0, PEAK); prof.lineTo(-W, WALL); prof.closePath();
  var nave = new THREE.Mesh(new THREE.ExtrudeGeometry(prof, { depth: D, bevelEnabled: false }), brickMat(0.35, 0.35));
  add(nave, 0, 0, -D);
  var slope = Math.hypot(W + 0.25, PEAK - WALL + 0.2), ang = Math.atan2(PEAK - WALL + 0.2, W + 0.25);
  [-1, 1].forEach(function (s) {
    var r = new THREE.Mesh(new THREE.BoxGeometry(slope + 0.2, 0.22, D + 0.5), roofMat);
    r.rotation.z = -s * ang; add(r, s * (W + 0.25) / 2, (WALL + PEAK) / 2 + 0.12, -D / 2);
  });

  /* 뾰족 아치 창 모양 */
  function lancet(w, h) {
    var s = new THREE.Shape(), a = w / 2, sh = h - w * 0.9;
    s.moveTo(-a, 0); s.lineTo(a, 0); s.lineTo(a, sh);
    s.quadraticCurveTo(a, sh + w * 0.55, 0, h);
    s.quadraticCurveTo(-a, sh + w * 0.55, -a, sh);
    s.closePath(); return new THREE.ShapeGeometry(s);
  }
  /* 정면 스테인드글라스 (두 개의 뾰족창 + 둥근 창) */
  var winFrame = new THREE.Mesh(lancet(3.0, 4.6), trimMat); add(winFrame, 0, 1.2, 0.02, false);
  [-0.68, 0.68].forEach(function (x) { add(new THREE.Mesh(lancet(1.05, 3.7), glassMat), x, 1.45, 0.05, false); });
  add(new THREE.Mesh(new THREE.CircleGeometry(0.32, 20), glassMat), 0, 5.3, 0.05, false);
  /* 정면 양옆 좁은 창, 옆벽 창 */
  [-2.4, 2.4].forEach(function (x) { add(new THREE.Mesh(lancet(0.45, 2.6), dimGlassMat), x, 1.6, 0.04, false); });
  for (var k = 0; k < 4; k++) {
    var z = -1.6 - k * 2;
    [-1, 1].forEach(function (s) {
      var m = new THREE.Mesh(lancet(0.6, 2.4), dimGlassMat);
      m.rotation.y = s * Math.PI / 2; add(m, s * (W + 0.02), 1.6, z, false);
    });
  }

  /* 탑 꼭대기 장식 (뾰족 기둥) */
  function pinnacles(x, y, z, half) {
    [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(function (c) {
      var p = new THREE.Mesh(new THREE.ConeGeometry(0.18, 0.9, 4), trimMat);
      add(p, x + c[0] * (half - 0.15), y + 0.45, z + c[1] * (half - 0.15));
    });
    var band = new THREE.Mesh(new THREE.BoxGeometry(half * 2 + 0.2, 0.25, half * 2 + 0.2), trimMat);
    add(band, x, y - 0.4, z);
  }
  function cross(x, y, z, s) {
    var g = new THREE.Group();
    var v = new THREE.Mesh(new THREE.BoxGeometry(0.12 * s, 1.5 * s, 0.12 * s), crossMat);
    var h = new THREE.Mesh(new THREE.BoxGeometry(0.85 * s, 0.12 * s, 0.12 * s), crossMat);
    h.position.y = 0.3 * s; g.add(v); g.add(h); g.position.set(x, y, z); church.add(g);
    var glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0xffe2a8, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }));
    glow.scale.set(5 * s, 5 * s, 1); glow.position.set(x, y + 0.2 * s, z); church.add(glow); glows.push(glow);
  }
  var glowTex = glowTexture(), glows = [];

  /* 왼쪽 앞 탑 + 철골 십자가탑 */
  var LT = { x: -4.3, z: -0.9, h: 7.6, half: 1.1 };
  add(new THREE.Mesh(new THREE.BoxGeometry(LT.half * 2, LT.h, LT.half * 2), brickMat(0.25, 0.9)), LT.x, LT.h / 2, LT.z);
  [-0.4, 0.4].forEach(function (x) { add(new THREE.Mesh(lancet(0.36, 3.2), dimGlassMat), LT.x + x, 2.4, LT.z + LT.half + 0.02, false); });
  pinnacles(LT.x, LT.h, LT.z, LT.half);
  (function lattice() {
    var base = LT.h, top = LT.h + 6.2, r0 = 0.95, r1 = 0.12, pts = [];
    function corner(i, t) { var r = r0 + (r1 - r0) * t, a = Math.PI / 4 + i * Math.PI / 2; return new THREE.Vector3(LT.x + Math.cos(a) * r, base + (top - base) * t, LT.z + Math.sin(a) * r); }
    var N = 7;
    for (var i = 0; i < 4; i++) {
      pts.push(corner(i, 0), corner(i, 1));
      for (var j = 0; j < N; j++) {
        var t0 = j / N, t1 = (j + 1) / N;
        pts.push(corner(i, t0), corner((i + 1) % 4, t0));
        pts.push(corner(i, t0), corner((i + 1) % 4, t1));
        pts.push(corner((i + 1) % 4, t0), corner(i, t1));
      }
    }
    var geo = new THREE.BufferGeometry().setFromPoints(pts);
    church.add(new THREE.LineSegments(geo, latticeMat));
    cross(LT.x, top + 0.75, LT.z, 0.9);
  })();

  /* 오른쪽 종탑 + 은빛 첨탑 */
  var RT = { x: 4.4, z: -0.6, h: 13, half: 1.2 };
  add(new THREE.Mesh(new THREE.BoxGeometry(RT.half * 2, RT.h, RT.half * 2), brickMat(0.27, 1.5)), RT.x, RT.h / 2, RT.z);
  [-0.42, 0.42].forEach(function (x) { add(new THREE.Mesh(lancet(0.36, 8.4), dimGlassMat), RT.x + x, 1.2, RT.z + RT.half + 0.02, false); });
  add(new THREE.Mesh(lancet(0.5, 1.4), trimMat), RT.x, RT.h - 2.4, RT.z + RT.half + 0.03, false);
  pinnacles(RT.x, RT.h, RT.z, RT.half);
  add(new THREE.Mesh(new THREE.BoxGeometry(1.5, 1.6, 1.5), brickMat(0.18, 0.2)), RT.x, RT.h + 0.8, RT.z);
  var spire = new THREE.Mesh(new THREE.ConeGeometry(0.95, 7.2, 8), spireMat);
  add(spire, RT.x, RT.h + 1.6 + 3.6, RT.z);
  add(new THREE.Mesh(new THREE.SphereGeometry(0.16, 12, 8), crossMat), RT.x, RT.h + 8.85, RT.z);
  cross(RT.x, RT.h + 9.75, RT.z, 1);

  /* ---------- 새 ---------- */
  var birds = [];
  var wingGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, -0.12), new THREE.Vector3(0, 0, 0.12), new THREE.Vector3(0.75, 0, 0)]);
  var birdMat = new THREE.MeshBasicMaterial({ color: 0xf6f1ea, side: THREE.DoubleSide });
  for (var b = 0; b < 7; b++) {
    var bird = new THREE.Group();
    var L = new THREE.Mesh(wingGeo, birdMat), R = new THREE.Mesh(wingGeo, birdMat);
    R.scale.x = -1; bird.add(L); bird.add(R);
    bird.userData = { L: L, R: R, r: 9 + b * 1.4, h: 12 + (b % 3) * 1.6, sp: 0.16 + (b % 4) * 0.025, ph: b * 0.9, fl: 7 + b % 3 };
    scene.add(bird); birds.push(bird);
  }

  /* ---------- 떠다니는 빛 알갱이 ---------- */
  var MOTES = 140, mpos = new Float32Array(MOTES * 3), mseed = [];
  for (var m = 0; m < MOTES; m++) {
    mpos[m * 3] = (Math.random() - 0.5) * 40; mpos[m * 3 + 1] = Math.random() * 22; mpos[m * 3 + 2] = (Math.random() - 0.5) * 30;
    mseed.push(Math.random() * 10);
  }
  var mgeo = new THREE.BufferGeometry(); mgeo.setAttribute('position', new THREE.BufferAttribute(mpos, 3));
  var motes = new THREE.Points(mgeo, new THREE.PointsMaterial({ map: glowTex, color: 0xffe6b0, size: 0.35, transparent: true, opacity: 0.8, depthWrite: false, blending: THREE.AdditiveBlending }));
  scene.add(motes);

  /* ---------- 빛 ---------- */
  scene.add(new THREE.HemisphereLight(0xc7d3ff, 0x3b2a20, 0.6));
  var sun = new THREE.DirectionalLight(0xffc690, 2.6);
  sun.position.set(-14, 22, -16); sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  var sc = sun.shadow.camera; sc.left = -18; sc.right = 18; sc.top = 24; sc.bottom = -6; sc.near = 1; sc.far = 70;
  sun.shadow.bias = -0.0006; scene.add(sun);
  var fill = new THREE.DirectionalLight(0x9fb2ff, 0.75); fill.position.set(12, 8, 20); scene.add(fill);
  var warm = new THREE.PointLight(0xffa04a, 0, 14, 2); warm.position.set(0, 3, 2.5); scene.add(warm);

  /* ---------- 카메라 움직임 ---------- */
  var mx = 0, my = 0, tmx = 0, tmy = 0, scrollP = 0, H = 1, wide = true, visible = true;
  window.addEventListener('pointermove', function (e) {
    tmx = (e.clientX / window.innerWidth) * 2 - 1; tmy = (e.clientY / window.innerHeight) * 2 - 1;
  }, { passive: true });
  window.addEventListener('scroll', function () { scrollP = Math.min(1, Math.max(0, window.scrollY / (H || 1))); }, { passive: true });

  function resize() {
    var w = hero.clientWidth, h = hero.clientHeight; H = h;
    wide = w / h > 1.05;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    if (wide) camera.setViewOffset(w, h, -w * 0.24, 0, w, h); else camera.clearViewOffset();
    camera.fov = wide ? 32 : 40;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);
  resize();

  var clock = new THREE.Clock(), elapsed = 0, started = false;
  function ease(t) { t = Math.min(1, Math.max(0, t)); return 1 - Math.pow(1 - t, 3); }

  function frame(dt) {
    var motion = reduce.matches ? 0 : 1;
    elapsed += dt;
    var intro = reduce.matches ? 1 : ease(elapsed / 3.2);
    mx += (tmx - mx) * 0.05; my += (tmy - my) * 0.05;

    var a = 0.32 + motion * (Math.sin(elapsed * 0.08) * 0.28 + mx * 0.22 + scrollP * 0.5);
    var rad = (wide ? 56 : 64) + (1 - intro) * 24 - scrollP * 5;
    var camY = 7 + (1 - intro) * 6 + motion * (-my * 1.4 - scrollP * 2.5);
    camera.position.set(Math.sin(a) * rad, camY, Math.cos(a) * rad - 3);
    camera.lookAt(0.6, (wide ? 12 : -3) - scrollP * 1.5, -3);

    var light = ease((elapsed - 0.6) / 2.6);
    if (reduce.matches) light = 1;
    var flick = 1 + motion * Math.sin(elapsed * 2.3) * 0.04;
    glassMat.emissiveIntensity = 1.05 * light * flick;
    dimGlassMat.emissiveIntensity = 0.35 * light;
    crossMat.emissiveIntensity = 1.4 * light;
    warm.intensity = 12 * light;
    glows.forEach(function (g, i) { g.material.opacity = (0.75 + motion * Math.sin(elapsed * 1.4 + i) * 0.15) * light; });

    birds.forEach(function (bd) {
      var u = bd.userData, t = elapsed * u.sp * motion + u.ph;
      bd.position.set(Math.cos(t) * u.r + 2, u.h + Math.sin(t * 2) * 0.6, Math.sin(t) * u.r - 4);
      bd.rotation.y = -t + Math.PI;
      var f = Math.sin(elapsed * u.fl) * 0.6 * motion;
      u.L.rotation.z = f; u.R.rotation.z = -f;
    });

    if (motion) {
      var p = mgeo.attributes.position.array;
      for (var i = 0; i < MOTES; i++) {
        p[i * 3 + 1] += dt * (0.25 + (mseed[i] % 1) * 0.3);
        p[i * 3] += Math.sin(elapsed * 0.5 + mseed[i]) * dt * 0.15;
        if (p[i * 3 + 1] > 22) p[i * 3 + 1] = 0;
      }
      mgeo.attributes.position.needsUpdate = true;
    }
    renderer.render(scene, camera);
  }

  function loop() {
    if (!visible || document.hidden) { started = false; return; }
    var dt = Math.min(clock.getDelta(), 0.05);
    frame(dt);
    if (reduce.matches) { started = false; return; }
    requestAnimationFrame(loop);
  }
  function start() { if (started) return; started = true; clock.getDelta(); requestAnimationFrame(loop); }

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (es) { visible = es[0].isIntersecting; if (visible) start(); }).observe(hero);
  }
  document.addEventListener('visibilitychange', function () { if (!document.hidden) start(); });
  reduce.addEventListener && reduce.addEventListener('change', function () { start(); });
  window.addEventListener('resize', function () { if (reduce.matches) frame(0); });

  hero.classList.add('has3d');
  start();
})();
