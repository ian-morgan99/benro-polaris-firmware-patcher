/* Read-only projection. No control transport, persistent state or timers. */
'use strict';
var last = null, rates = [], message = '', trims = [0, 0, 0];

function paint() {
  var amended = rates.map(function (rate, i) {
    var sum = rate + trims[i];
    return Number.isFinite(rate) && Number.isFinite(trims[i]) &&
      Math.abs(sum) <= 0.25 ? sum : null;
  });
  self.postMessage({rates:rates, amended:amended, message:message});
}

function clear(reason) {
  last = null;
  rates = [];
  trims = [0, 0, 0];
  message = reason;
  paint();
}

function angle(text) {
  if (typeof text !== 'string' || !/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(text)) return NaN;
  var value = Number(text);
  return Math.abs(value) <= 2 * Math.PI ? value : NaN;
}

function observe(d) {
  if (!d || d.tracking !== true) return clear('Waiting for active Astro tracking…');
  if (!Number.isFinite(d.up) || !Number.isFinite(d.age) || d.age < 0 ||
      d.age > 7500 || d.age > d.up || !Number.isSafeInteger(d.count) || d.count < 1 ||
      !Array.isArray(d.values) || d.values.length !== 3) {
    return clear('Angles unavailable or stale.');
  }
  var time = d.up - d.age;
  if (last && d.count === last.count) {
    if (Math.abs(time - last.time) > 2) clear('Inconsistent angle timestamp.');
    return;
  }
  if (last && (d.count < last.count || time <= last.time || time - last.time > 12000)) {
    clear('Sample gap. Measuring again…');
  }
  var angles = d.values.map(angle);
  if (!last) {
    last = { count: d.count, time: time, angles: angles };
    message = 'Measuring over at least 5 seconds…';
    paint();
    return;
  }
  var seconds = (time - last.time) / 1000;
  if (seconds < 5) {
    // Immediately retire an invalid axis even between displayed windows.
    angles.forEach(function (angle, i) {
      if (!Number.isFinite(angle)) {
        last.angles[i] = NaN;
        rates[i] = null;
        trims[i] = 0;
      }
    });
    paint();
    return;
  }
  rates = angles.map(function (value, i) {
    var diff = value - last.angles[i];
    var speed = Math.atan2(Math.sin(diff), Math.cos(diff)) * 180 / Math.PI / seconds;
    if (Math.abs(speed) <= 0.25) return speed;
    trims[i] = 0;
    return NaN;
  });
  last = { count: d.count, time: time, angles: angles };
  message = seconds.toFixed(1) + ' s sample · — unavailable or outside preview range';
  paint();
}

self.onmessage = function (event) {
  var data = event.data;
  if (data && Array.isArray(data.trims) && data.trims.length === 3) {
    trims = data.trims;
    paint();
  } else observe(data);
};
