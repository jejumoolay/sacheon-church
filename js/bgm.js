/* 사천교회 — 배경음악 3곡 (내마음의 종소리 · 두려워 말라 · 아무것도 염려하지 말고)
 * - 잔잔한 소리(25%)로 천천히 커지며, 3곡을 무작위 순서로 이어서 계속 재생
 * - 브라우저가 소리 자동재생을 막으면, 방문자가 화면을 처음 누르거나 키를 누를 때 시작
 * - 오른쪽 아래 ♪ 단추로 끄고 켜기 (끈 상태는 다음 방문에도 기억)
 * - 영상 팝업이 열려 있거나 다른 탭/앱으로 가면 잠시 멈춤
 */
(function () {
  'use strict';
  var VOL = 0.25, KEY = 'sacheon-bgm';
  var SONGS = [['audio/bgm.mp3', '내마음의 종소리'], ['audio/bgm2.mp3', '두려워 말라'], ['audio/bgm3.mp3', '아무것도 염려하지 말고']];
  var order = [], pos = 0, last = -1;
  function shuffle() {                       // 무작위 순서, 바로 앞 곡이 다시 처음에 오지 않게
    order = SONGS.map(function (_, i) { return i; });
    for (var i = order.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = order[i]; order[i] = order[j]; order[j] = t; }
    if (order.length > 1 && order[0] === last) { order.push(order.shift()); }
    pos = 0;
  }
  function song() { return SONGS[order[pos]]; }
  shuffle();
  /* 첫 재생 전에는 받지 않는다(preload='none'): 모바일 데이터를 아끼기 위해서.
   * 브라우저가 소리 자동재생을 허락한 경우(Chrome의 getAutoplayPolicy)에만 화면을 열자마자 재생하고,
   * 대부분의 브라우저처럼 허락하지 않으면 방문자가 처음 화면을 누르거나 키를 누를 때 파일을 받는다. */
  var au = new Audio();
  au.preload = 'none'; au.volume = 0;
  au.src = song()[0];
  au.id = 'bgmAudio'; au.setAttribute('aria-hidden', 'true'); au.style.display = 'none'; document.body.appendChild(au);
  au.addEventListener('ended', function () {   // 다음 곡으로
    last = order[pos]; pos++; if (pos >= order.length) shuffle();
    au.src = song()[0]; label();
    if (want && !held) au.play().catch(function () {});
  });

  var btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'bgm';
  btn.innerHTML = '<span class="bgm-bars" aria-hidden="true"><i></i><i></i><i></i><i></i></span><span class="bgm-off" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/><path d="M3 3l18 18"/></svg></span>';
  document.body.appendChild(btn);

  var want = localStorage.getItem(KEY) !== 'off';  // 방문자가 원하는 상태
  var held = false;                                // 영상·숨김 때문에 잠시 멈춤
  var fadeT = null;

  function label() {
    var on = !au.paused;
    btn.classList.toggle('on', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.setAttribute('aria-label', on ? '배경음악 끄기' : '배경음악 켜기');
    btn.title = (on ? '배경음악 끄기' : '배경음악 켜기') + ' — 지금 곡: ' + song()[1];
  }
  function fade(to, ms, done) {
    clearInterval(fadeT);
    var from = au.volume, t0 = Date.now();
    fadeT = setInterval(function () {
      var k = Math.min(1, (Date.now() - t0) / ms);
      au.volume = Math.max(0, Math.min(1, from + (to - from) * k));
      if (k >= 1) { clearInterval(fadeT); if (done) done(); }
    }, 50);
  }
  function play() {
    if (!want || held || !au.paused) return Promise.resolve();
    var p = au.play();
    if (p && p.then) {
      return p.then(function () { fade(VOL, 3000); label(); }).catch(function () { label(); throw 0; });
    }
    fade(VOL, 3000); label(); return Promise.resolve();
  }
  function stop(soft) {
    if (au.paused) return;
    if (soft) fade(0, 600, function () { au.pause(); label(); });
    else { clearInterval(fadeT); au.pause(); au.volume = 0; label(); }
  }

  btn.addEventListener('click', function () {
    if (au.paused) { want = true; localStorage.removeItem(KEY); play().catch(function () {}); }
    else { want = false; localStorage.setItem(KEY, 'off'); stop(true); }
  });

  /* 자동재생이 막혔을 때: 처음 누르거나 키를 누를 때 시작 */
  function unlock(e) {
    if (e && e.target && e.target.closest && e.target.closest('.bgm')) return; // ♪ 단추는 따로 처리
    if (held || isVideoOpen()) return;
    play().then(off, function () {});
  }
  function off() { ['pointerdown', 'touchend', 'keydown', 'click'].forEach(function (t) { removeEventListener(t, unlock, true); }); }
  ['pointerdown', 'touchend', 'keydown', 'click'].forEach(function (t) { addEventListener(t, unlock, true); });

  /* 영상 팝업(실시간 방송·설교·앨범 영상)이 열리면 잠시 멈춤 */
  function isVideoOpen() {
    var m = document.getElementById('modal'), lb = document.getElementById('lb');
    return !!((m && !m.hidden && m.querySelector('iframe')) || (lb && !lb.hidden && lb.querySelector('iframe')));
  }
  var wasOn = false;
  function check() {
    var v = isVideoOpen() || document.hidden;
    if (v && !held) { held = true; wasOn = !au.paused; stop(false); }
    else if (!v && held) { held = false; if (wasOn) play().catch(function () {}); }
  }
  new MutationObserver(check).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden'] });
  document.addEventListener('visibilitychange', check);

  label();
  var autoOK = false;
  try { autoOK = !!(navigator.getAutoplayPolicy && navigator.getAutoplayPolicy('mediaelement') === 'allowed'); } catch (_) {}
  if (want && autoOK) play().then(off, function () {});
})();
