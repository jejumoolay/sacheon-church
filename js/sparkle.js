/* 사천교회 — 첫 화면 아래에서 안개처럼 천천히 피어오르는 반짝이는 빛가루 */
(function () {
  'use strict';
  var hero = document.querySelector('.hero');
  var cv = document.getElementById('sparkle');
  if (!hero || !cv || !cv.getContext) return;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  var g = cv.getContext('2d');
  var W = 0, H = 0, dpr = 1, parts = [], visible = true, running = false, last = 0;

  /* 빛 알갱이 한 개 모양 (미리 그려 두고 찍어 냄) */
  var dot = document.createElement('canvas'); dot.width = dot.height = 64;
  (function () {
    var d = dot.getContext('2d'), gr = d.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, 'rgba(255,250,235,1)');
    gr.addColorStop(0.18, 'rgba(255,232,180,.85)');
    gr.addColorStop(0.45, 'rgba(255,205,130,.25)');
    gr.addColorStop(1, 'rgba(255,200,120,0)');
    d.fillStyle = gr; d.fillRect(0, 0, 64, 64);
  })();

  function spawn(p, fresh) {
    p.x = Math.random() * W;
    p.y = fresh ? H * (0.45 + Math.random() * 0.6) : H + 10 + Math.random() * 40;
    p.r = 1.5 + Math.pow(Math.random(), 2.2) * 9;      // 대부분 작고, 가끔 큰 빛
    p.vy = 7 + Math.random() * 16;                       // 초당 올라가는 속도(px)
    p.sw = 8 + Math.random() * 22;                       // 좌우로 흔들리는 폭
    p.sf = 0.15 + Math.random() * 0.35;                  // 흔들리는 빠르기
    p.ph = Math.random() * Math.PI * 2;
    p.tw = 0.8 + Math.random() * 2.2;                    // 반짝이는 빠르기
    p.top = H * (0.25 + Math.random() * 0.35);           // 여기쯤에서 사라짐
    p.age = 0;
    return p;
  }
  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = hero.clientWidth; H = hero.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    var n = Math.round(Math.min(150, Math.max(55, W * H / 9000)));
    parts = []; for (var i = 0; i < n; i++) parts.push(spawn({}, true));
  }

  function draw(dt, t) {
    g.clearRect(0, 0, W, H);
    g.globalCompositeOperation = 'lighter';
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      p.age += dt; p.y -= p.vy * dt;
      var x = p.x + Math.sin(t * p.sf + p.ph) * p.sw;
      // 아래에서 서서히 나타나 위로 갈수록 옅어짐
      var rise = Math.min(1, (H - p.y) / (H * 0.18));
      var fade = Math.max(0, Math.min(1, (p.y - p.top) / (H * 0.25)));
      var tw = 0.55 + 0.45 * Math.sin(t * p.tw + p.ph);
      var a = Math.max(0, rise) * fade * tw * (p.r > 6 ? 0.45 : 0.9);
      if (a > 0.01) {
        g.globalAlpha = a;
        var s = p.r * 2;
        g.drawImage(dot, x - s, p.y - s, s * 2, s * 2);
      }
      if (p.y < p.top || fade <= 0 && p.age > 2) spawn(p, false);
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
  }

  function loop(now) {
    if (!visible || document.hidden || reduce.matches) { running = false; return; }
    var dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
    draw(dt, now / 1000);
    requestAnimationFrame(loop);
  }
  function start() {
    if (running || reduce.matches) return;
    running = true; last = performance.now(); requestAnimationFrame(loop);
  }

  window.addEventListener('resize', function () { resize(); if (reduce.matches) g.clearRect(0, 0, W, H); });
  if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { visible = es[0].isIntersecting; if (visible) start(); }).observe(hero);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) start(); });
  if (reduce.addEventListener) reduce.addEventListener('change', function () { if (reduce.matches) g.clearRect(0, 0, W, H); else start(); });
  resize(); start();
})();
