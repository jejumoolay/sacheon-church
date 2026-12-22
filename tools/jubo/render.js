// HTML 주보 → PDF. 쪽마다 내용이 넘치면 글자를 조금씩 줄여 한 쪽에 맞춥니다.
// node render.js 입력.html 출력.pdf [쪽그림폴더]  (쪽그림폴더를 주면 p1.jpg … p6.jpg도 저장)
const {chromium} = require('playwright');
(async () => {
  const [src, out, imgDir] = process.argv.slice(2);
  const b = await chromium.launch();
  try {
    const p = await b.newPage({deviceScaleFactor: 2.5});
    await p.goto('file://' + src, {waitUntil: 'networkidle', timeout: 60000});
    await p.evaluate(() => document.fonts.ready);
    const fontsOk = await p.evaluate(() => document.fonts.check('700 16px "Noto Sans KR"') && document.fonts.check('900 16px "Noto Sans KR"'));
    if (!fontsOk) throw new Error('글꼴(Noto Sans KR)을 불러오지 못했습니다');
    const bad = await p.evaluate(() => {
      const res = [];
      document.querySelectorAll('.pg:not(.cover) .body').forEach((el, i) => {
        let fs = parseFloat(el.dataset.fs || '10.5');  // 특별 주보는 큰 글씨에서 시작
        el.style.fontSize = fs + 'pt';
        while (el.scrollHeight > el.clientHeight + 1 && fs > 7) { fs -= 0.25; el.style.fontSize = fs + 'pt'; }
        if (el.scrollHeight > el.clientHeight + 1) res.push(`${i + 2}쪽 내용이 너무 길어 한 쪽에 들어가지 않습니다`);
      });
      const st = document.querySelector('.staff');
      if (st) {
        document.querySelectorAll('.staff .srow').forEach(r => {  // 한 줄이 길면 그 줄만 줄임
          let f = 1; while (r.scrollWidth > r.clientWidth + 1 && f > 0.6) { f -= 0.04; r.style.fontSize = f + 'em'; }
        });
        let fs = 15; while (st.scrollHeight > st.clientHeight + 1 && fs > 10) { fs -= 0.5; st.style.fontSize = fs + 'pt'; }
        if (st.scrollHeight > st.clientHeight + 1) res.push('표지 섬기는 분들이 넘칩니다');
      }
      return res;
    });
    if (bad.length) throw new Error(bad.join(', '));
    await p.pdf({path: out, preferCSSPageSize: true, printBackground: true});
    if (imgDir) {
      const fs = require('fs'), path = require('path');
      fs.mkdirSync(imgDir, {recursive: true});
      for (const f of fs.readdirSync(imgDir)) if (/^p\d+\.jpg$/.test(f)) fs.unlinkSync(path.join(imgDir, f));
      const pgs = await p.$$('.pg');
      for (let i = 0; i < pgs.length; i++) await pgs[i].screenshot({path: path.join(imgDir, `p${i + 1}.jpg`), type: 'jpeg', quality: 80});
    }
  } finally { await b.close(); }
})().catch(e => { console.error(e.message); process.exit(1); });
