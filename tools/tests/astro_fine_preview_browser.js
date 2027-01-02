/* Offline only. Run with playwright-core in NODE_PATH and CHROME set.
 * Intercept every request, including the initial navigation. No live mount. */
'use strict';
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '../../container/astro/webui');

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME});
  try {
    const page = await browser.newPage({viewport:{width:375,height:812}, serviceWorkers:'block'});
    page.setDefaultTimeout(5000);
    const requests = [], errors = [];
    let count = 1, up = 20000, age = 0, connects = 1, tracking = 1;
    let values = 'yaw:3.141500;pitch:0.010000;roll:0;';
    const sample = () => ({status:'up', connects, up_ms:up, opcodes:{
      265:{args:'RD:0;V:0;R:100,200;',age_ms:0,count:1},
      284:{args:'mode:8;track:'+tracking+';speed:2;', age_ms:5, count},
      517:{args:values, age_ms:age, count}
    }});
    page.on('pageerror', e => errors.push(e.message));
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      const name = url.pathname;
      requests.push([route.request().method(), name, route.request().postData()]);
      if (name === '/fine-preview.js' && url.search !== '?preview=1')
        return route.fulfill({status:403,body:'disabled'});
      if (url.origin !== 'http://preview.test') return route.abort();
      if (/^\/(?:[a-z-]+\.(?:html|js|css))?$/.test(name)) {
        return route.fulfill({path:path.join(root, name === '/' ? 'index.html' : name)});
      }
      return route.fulfill({json:name === '/api/link' ? sample() : name === '/api/astro' ? {active:true} : {}});
    });
    await page.goto('http://preview.test/?astro-fine-preview=1');
    const check = page.locator('#astro-fine-preview');
    const frames = () => requests.filter(r => r[1] === '/fine-preview.js').length;
    await page.locator('[data-tab=astro]').click();
    await page.waitForFunction(() => S.link === 'up' && S.expoLoaded);
    await check.evaluate(box => {
      localStorage.setItem(box.id, '1');
      box.click();
      box.dispatchEvent(new MouseEvent('click'));
      box.checked = true;
      box.dispatchEvent(new Event('change'));
    });
    await page.waitForTimeout(700);
    assert.equal(frames(), 0);
    assert.equal(await check.isChecked(), false);
    await check.evaluate(box => { box.setAttribute('aria-checked','true'); });
    await page.waitForTimeout(600);
    assert.equal(frames(), 0);
    await check.evaluate(box => { box.setAttribute('aria-checked','false'); });
    const jogKeys = ['ArrowUp','ArrowDown','ArrowLeft','ArrowRight',',','.'];
    const moves = () => requests.filter(r => r[1] === '/api/move').map(r => r[2]);
    async function checkNoJog(target) {
      const n = moves().length;
      await target.focus();
      for (const key of jogKeys) await page.keyboard.press(key);
      await page.waitForTimeout(200);
      assert.equal(moves().length, n, 'keyboard jog outside Control');
    }
    await checkNoJog(check);
    await checkNoJog(page.locator('[data-tab=astro]'));
    const start = requests.length;
    await check.click();
    const f = page.locator('#fine-panel');
    const rows = f.locator('tbody tr');
    await f.getByText(/Measuring over/).waitFor({timeout:4000});
    assert.equal(frames(), 1);
    await checkNoJog(check);
    assert.equal(await rows.first().locator('td').first().innerText(), '—');
    count++; up += 5000;
    values = 'yaw:-3.141500;pitch:0.009000;roll:0.000300;';
    await f.getByText(/5.0 s sample/).waitFor({timeout:4000});
    const output = i => rows.nth(i).locator('td').allTextContents();
    assert.deepEqual(await output(0), ['0.00212','','0.00212']);
    assert.deepEqual(await output(1), ['-0.01146','','-0.01146']);
    assert.deepEqual(await output(2), ['0.00344','','0.00344']);
    await f.locator('input').first().fill('-0.00100');
    await f.getByText('0.00112').waitFor();
    assert.deepEqual(await output(0), ['0.00212','','0.00112']);
    if (process.env.PREVIEW_CAPTURE) {
      await check.locator('..').screenshot({path:process.env.PREVIEW_CAPTURE});
    }
    await f.locator('input').nth(1).fill('1');
    await page.waitForTimeout(100);
    assert.equal((await output(1))[2], '—');
    assert.equal(await f.evaluate(el => el.scrollWidth <= el.clientWidth),true);
    await page.waitForTimeout(150);
    assert.deepEqual(requests.slice(start).filter(r => r[0] !== 'GET'), []);
    await f.locator('input').last().press('ArrowUp');
    await page.waitForTimeout(100);
    assert.deepEqual(requests.slice(start).filter(r => r[0] !== 'GET'), []);
    age = 8000; up += 8000;
    await f.getByText(/Angles unavailable/).waitFor({timeout:4000});
    assert.deepEqual(await output(0), ['—','','—']);
    await check.focus();
    await page.keyboard.down('ArrowRight');
    await check.click();
    await page.waitForTimeout(1100);
    await page.keyboard.up('ArrowRight');
    assert.equal(moves().length, 0);
    assert.equal(await page.locator('#fine-panel input').count(), 0);
    assert.equal(await page.evaluate(() => finePanel),null);
    assert.deepEqual(requests.slice(start).filter(r => r[0] !== 'GET'), []);
    age = 0; count++;
    await check.click();
    await f.getByText(/Measuring over/).waitFor({timeout:4000});
    up += 5000; count++;
    await f.getByText(/5.0 s sample/).waitFor();
    // Polling continues but the server returns identical cached samples.
    await page.waitForFunction(() => finePanel === null, null, {timeout:9500});
    assert.equal(await check.isChecked(), false);
    await check.click();
    await f.getByText(/Measuring over/).waitFor();
    connects++;
    await page.waitForFunction(() => document.querySelector('#astro-fine-preview').getAttribute('aria-checked') === 'false');
    assert.equal(await page.locator('#fine-panel input').count(), 0);
    await check.click();
    await f.getByText(/Measuring over/).waitFor({timeout:4000});
    tracking = 0;
    await page.waitForFunction(() => document.querySelector('#astro-fine-preview').getAttribute('aria-checked') === 'false');
    tracking = 1;
    await check.click();
    await f.getByText(/Measuring over/).waitFor({timeout:4000});
    await page.evaluate(() => window.dispatchEvent(new Event('pagehide')));
    assert.equal(await check.isChecked(), false);
    await check.click();
    await f.getByText(/Measuring over/).waitFor({timeout:4000});
    await page.locator('[data-tab=control]').click();
    assert.equal(await check.isChecked(), false);
    // Positive control: preserving ordinary jog matters as much as blocking it elsewhere.
    await page.locator('[data-tab=control]').focus();
    await page.keyboard.down('ArrowRight');
    await page.waitForTimeout(1100);
    assert.equal(moves()[0], 'axis=pan&speed=900');
    assert.equal(moves().at(-1), 'axis=pan&speed=0', 'missing keyup must expire');
    await page.keyboard.up('ArrowRight');
    await page.keyboard.down('ArrowLeft');
    await page.waitForTimeout(100);
    await page.locator('#gear').focus();
    await page.waitForTimeout(300);
    assert.equal(moves().at(-1), 'axis=pan&speed=0');
    await page.keyboard.up('ArrowLeft');
    await page.locator('[data-tab=control]').focus();
    await page.keyboard.down('ArrowUp');
    await page.locator('[data-tab=astro]').click();
    await page.waitForTimeout(200);
    const stopped = moves().length;
    await page.waitForTimeout(650);
    await page.keyboard.up('ArrowUp');
    assert.equal(moves().length, stopped, 'hold survived tab exit');
    const before = frames();
    await page.reload();
    await page.waitForTimeout(650);
    assert.equal(frames(), before);
    assert.deepEqual(errors, []);
    console.log('PASS isolated Astro preview, real trusted toggle, no writes, telemetry, reset and expiry');
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode=1; });
