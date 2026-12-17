/* 사천교회 — 스크롤하면 입체적으로 나타나기, 마우스를 따라 기울어지는 카드, 스크롤 진행 막대 */
(function () {
  'use strict';
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 스크롤 진행 막대 */
  var bar = document.createElement('div');
  bar.className = 'progress'; bar.setAttribute('aria-hidden', 'true');
  document.body.appendChild(bar);
  function prog() {
    var h = document.documentElement.scrollHeight - window.innerHeight;
    bar.style.transform = 'scaleX(' + (h > 0 ? window.scrollY / h : 0).toFixed(4) + ')';
  }
  window.addEventListener('scroll', prog, { passive: true }); prog();

  /* 스크롤하면 입체적으로 나타나기 [선택자, 차례로(true)] */
  var groups = [
    ['section > .wrap > h2', false], ['section > .wrap > .lead', false], ['.strip .wrap > div', true],
    ['.wtable', false], ['.wcard', true], ['.dept', false], ['.ngrid > *', true], ['.side > *', true],
    ['.serm', true], ['.pgrid > *', true], ['.vbox', true], ['.confess', false], ['.sgrp', true],
    ['.htabs', false], ['.tl > li', true], ['.hfacts', false], ['.hcard', true],
    ['.rail figure', true], ['.vis > *', true]
  ];
  var items = [];
  groups.forEach(function (g) {
    document.querySelectorAll(g[0]).forEach(function (el, i) {
      if (el.classList.contains('reveal')) return;
      el.classList.add('reveal');
      if (g[1]) el.style.setProperty('--d', (i % 4) * 0.09 + 's');
      items.push(el);
    });
  });
  if (reduce || !('IntersectionObserver' in window)) {
    items.forEach(function (el) { el.classList.add('in'); });
  } else {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    items.forEach(function (el) { io.observe(el); });
  }

  /* 마우스를 따라 기울어지는 카드 (마우스가 있는 기기에서만) */
  if (reduce || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
  document.querySelectorAll('.card, .dept, .vbox, .hcard, .rail figure, .pgrid img, .hfacts').forEach(function (el) {
    el.classList.add('tilt');
    var max = el.matches('.hfacts, .dept, .card') ? 4 : 8;
    el.addEventListener('pointermove', function (e) {
      var r = el.getBoundingClientRect();
      var px = (e.clientX - r.left) / r.width - 0.5, py = (e.clientY - r.top) / r.height - 0.5;
      el.style.transition = 'transform .08s linear, box-shadow .2s';
      el.style.transform = 'perspective(900px) rotateX(' + (-py * max).toFixed(2) + 'deg) rotateY(' + (px * max * 1.2).toFixed(2) + 'deg) translateZ(10px)';
      el.style.setProperty('--gx', ((px + 0.5) * 100).toFixed(1) + '%');
      el.style.setProperty('--gy', ((py + 0.5) * 100).toFixed(1) + '%');
      el.classList.add('tilting');
    });
    el.addEventListener('pointerleave', function () {
      el.style.transition = 'transform .6s cubic-bezier(.2,.8,.2,1), box-shadow .3s';
      el.style.transform = '';
      el.classList.remove('tilting');
    });
  });
})();
