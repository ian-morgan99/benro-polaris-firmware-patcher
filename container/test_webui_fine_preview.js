'use strict';
const assert = require('node:assert/strict');
const vm = require('node:vm');
const read = name => require('node:fs').readFileSync(__dirname + '/astro/webui/' + name, 'utf8');
const app = read('app.js'), html = read('index.html'), worker = read('fine-preview.js');
const gate = app.slice(app.indexOf('var finePanel ='), app.indexOf('function wireAstro()'));
assert.match(html, /aria-checked="false"\s+aria-controls="fine-panel" id="astro-fine-preview"/);
assert.doesNotMatch(html, /fine-preview\.js/);
assert.equal(app.split('/fine-preview.js').length, 2);
assert.match(app, /if \(finePanel\) forwardFineSample\(d\)/);
assert.doesNotMatch(gate + worker,
  /\/api\/|\b(fetch|importScripts|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|send|post|startHold|moveAxis|stopEverything|eval)\b/);

// Execute the actual gate without transport or real timers.
const handlers = {}, elements = {};
for (const id of ['astro-fine-preview','fine-panel','fine-hint','tab-astro','astro-controls','fine-template']) {
  elements['#'+id] = {hidden:false, content:{cloneNode(){}}, appendChild(){},
    addEventListener(k,fn){handlers[k]=fn;},
    setAttribute(k,v){this[k]=v;}, getAttribute(k){return this[k];}};
}
let made = 0, terminated = 0, delivered = 0;
const ctx = vm.createContext({
  $: id => elements[id], $$: () => [], navigator:{userActivation:{isActive:true}},
  document:{hidden:false, addEventListener(){}}, window:{addEventListener(){}},
  performance, S:{link:'up', ops:{}}, kv: () => ({}), setTimeout(){}, clearTimeout(){},
  Worker: class {
    constructor(url) { assert.equal(url, '/fine-preview.js?preview=1'); made++; }
    postMessage(){ delivered++; }
    terminate(){ terminated++; }
  }
});
vm.runInContext(gate + '\nwireFineGate();', ctx);
const trusted = () => handlers.click({isTrusted:true});
handlers.click({isTrusted:false});
ctx.document.hidden = true; trusted(); ctx.document.hidden = false;
ctx.navigator.userActivation.isActive = false; trusted(); ctx.navigator.userActivation.isActive = true;
ctx.S.link = 'down'; trusted(); ctx.S.link = 'up';
elements['#tab-astro'].hidden = true; trusted(); elements['#tab-astro'].hidden = false;
assert.equal(made, 0);
trusted();
assert.equal(made, 1);
ctx.forwardFineSample({status:'up',connects:1});
assert.equal(delivered, 1);
ctx.forwardFineSample({status:'up',connects:2});
assert.equal(terminated, 1);
assert.equal(ctx.finePanel, null);
trusted(); trusted();
assert.equal(terminated, 2);
assert.equal(ctx.finePanel, null);

// Neither repeated HTTP success nor fresh angles can renew a frozen mode.
for (const [name, limit] of [['sample', 7500], ['mode', 12000]]) {
  let clock = 0;
  ctx.performance = {now: () => clock};
  trusted();
  const panel = ctx.finePanel;
  const sample = {age_ms:100, count:1};
  assert(ctx.watchFineSource(panel, name, sample, 500, limit));
  clock = limit - 101;
  assert(ctx.watchFineSource(panel, name, sample, 500, limit));
  clock++;
  assert.equal(ctx.watchFineSource(panel, name, sample, 500, limit), false);
  assert.equal(ctx.finePanel, null);
}

// Only the worker is given cached angles. Missing and stopped axes differ.
let result;
const scope = {postMessage(m){ result = m; }};
vm.runInNewContext(worker, {self:scope});
const observe = data => scope.onmessage({data});
const sample = (count, up, values, age=0) => observe({tracking:true, count, up, values, age});
const start = ['0','0',undefined];
sample(1, 1000, start);
sample(1, 1500, start, 500);
assert.equal(result.rates.length, 0);
sample(2, 6000, ['0.0001','0',undefined]);
assert.equal(result.rates[0].toFixed(5), '0.00115');
assert.equal(result.rates[1], 0);
assert.equal(result.amended[2], null);
observe({trims:[0.00001, NaN, 0]});
assert.equal(result.amended[0].toFixed(5), '0.00116');
assert.equal(result.amended[1], null);
sample(3, 6100, ['bad','0','0']);
assert.equal(result.amended[0], null);
sample(4, 15000, start, 8000);
assert.equal(result.rates.length, 0);
sample(5, 16000, start);
sample(6, 21000, start);
assert.equal(result.amended[0], 0);
observe({tracking:false});
assert.equal(result.rates.length, 0);
console.log('PASS default-off gate, read-only preview, independent estimates and stale-sample clearing');

// Test the exact key handlers and hold timers on every offline run, even
// where a Chromium installation is unavailable.
{
  const listeners = {}, calls = [];
  let now = 0, renewal;
  const control = {hidden:true, contains: () => false};
  const doc = {
    body:{}, hidden:false, hasFocus: () => true,
    addEventListener(type, fn) { listeners[type] = fn; }
  };
  const jog = vm.createContext({
    S:{link:'up',gear:3}, document:doc, navigator:{},
    performance:{now: () => now}, Date:{now: () => now},
    $: id => id === '#tab-control' ? control : null,
    setInterval(fn) { renewal = fn; return 1; },
    clearInterval() { renewal = null; },
    post(path,data) { assert.equal(path, '/api/move'); calls.push(data.speed); },
    stopEverything() { calls.push('stop'); }
  });
  const holds = app.slice(app.indexOf('var RENEW_MS'), app.indexOf('function resetSticks()'));
  const keys = app.slice(app.indexOf('  var keymap ='), app.indexOf('  /* THE GUARANTEED RELEASE'));
  vm.runInContext(holds + '\n' + keys, jog);
  const press = (key,repeat=false) => listeners.keydown({key,isTrusted:true,repeat,preventDefault(){}});
  doc.activeElement = doc.body;
  for (const key of ['ArrowUp','ArrowDown','ArrowLeft','ArrowRight',',','.']) press(key);
  assert.deepEqual(calls, []);
  control.hidden = false;
  doc.activeElement = {};
  press('ArrowUp');
  assert.deepEqual(calls, []);
  doc.activeElement = doc.body;
  press('ArrowRight');
  now = 700;
  press('ArrowRight',true);
  now = 850;
  renewal();
  assert.deepEqual(calls, [900,900]);
  now = 1100;
  renewal();
  assert.equal(renewal, null);
  assert.equal(calls.at(-1), 0);
  press('ArrowRight',true);
  assert.equal(renewal, null);
  press('ArrowLeft');
  control.hidden = true;
  now += 200;
  renewal();
  assert.deepEqual(calls.slice(-2), [-900,0]);
  press('Escape');
  assert.equal(calls.at(-1), 'stop');
  console.log('PASS keyboard scope, expiry, repeat, lost keyup, tab exit and emergency stop');
}
