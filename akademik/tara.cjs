// Yalnız engelli durumda, sentetik katalog veya yetki ayarı olmadan.
const { chromium } = require(require.resolve('playwright-core', {paths: [__dirname + '/../frontend']}));
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');

(async () => {
  const port = 18746;
  const app = spawn('.venv/Scripts/python.exe', ['-B', '-m', 'streamlit', 'run', 'akademik/merkez.py',
    '--server.address=127.0.0.1', '--server.port=' + port, '--server.headless=true', '--browser.gatherUsageStats=false'],
    {stdio: 'inherit', windowsHide: true});
  let browser;
  try {
    browser = await chromium.launch({headless: true});
    const p = await browser.newPage({ viewport: {width: 1400, height: 980} });
    p.setDefaultTimeout(45000);
    const errors = [];
    p.on('pageerror', err => errors.push(err.message));
    p.on('request', req => { if (/trendyol\.com/.test(req.url())) errors.push('Beklenmeyen ağ isteği'); });
    for (let i = 0; i < 45; i++) {
      try { await p.goto('http://127.0.0.1:' + port); break; }
      catch { await p.waitForTimeout(1000); }
    }
    const labels = p.locator('[role=radiogroup] label');
    await labels.first().waitFor();
    const states = ['Tarama durdu.', 'Gösterilecek doğrulanmış', 'Alan doluluk oranları',
      'Henüz sayısal bulgu yok', 'Veri kullanım sınırları'];
    assert.equal(await labels.count(), states.length);
    for (const [i, state] of states.entries()) {
      await labels.nth(i).click();
      await p.getByText(state, {exact: false}).first().waitFor();
      assert.equal(await p.locator('[data-testid=stException], [data-testid=stDownloadButton]').count(), 0);
      assert.doesNotMatch(await p.locator('body').innerText(), /Open Beauty Facts|53\.896|21\.068/);
      if (i === 0) {
        await p.locator('[data-testid=stMetricValue]').nth(3).waitFor();
        assert.equal(await p.locator('[data-testid=stMetricValue]').count(), 4);
        for (const el of await p.locator('[data-testid=stMetricValue]').all()) assert.equal(await el.innerText(), '0');
      }
      if (i === 3) {
        const questions = p.locator('[data-testid=stExpander]');
        await questions.nth(9).waitFor();
        assert.equal(await questions.count(), 10);
        for (let j = 0; j < 10; j++) {
          const q = questions.nth(j);
          if (j > 0) await q.locator('summary').click();
          await q.locator('[data-testid=stCaptionContainer]').first().waitFor();
          assert.match(await q.locator('summary').innerText(), new RegExp('(^|\\s)' + (j + 1) + '\\.'));
        }
        console.log('10 soru açıldı');
      }
      console.log('OK', await labels.nth(i).innerText());
    }
    await p.getByRole('button', {name:'Durumu yenile'}).click();
    await p.waitForTimeout(800);
    assert.deepEqual(errors, []);
    await p.goto('about:blank');
    await p.waitForTimeout(1000);
  } finally {
    if (browser) await browser.close();
    app.kill();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
