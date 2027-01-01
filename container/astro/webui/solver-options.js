/* One explicit choice for Gallery, Astro and Legacy. Only the backend is
 * remembered. Never carry coordinates or a lens hint into a new session. */
var PolarisSolver = (function () {
  'use strict';
  var key = 'polaris.web.solver';
  var fields = ['solver', 'focal', 'sensor', 'ra', 'dec', 'radius'];
  var groups = [];
  var notify;

  function render(root) {
    root.innerHTML =
      '<label>Solver <select name="solver"><option value="reference">Astrometry.net</option>' +
      '<option value="native">Built-in catalogue (experimental)</option></select></label>' +
      '<details><summary>Image scale and optional sky hint</summary>' +
      [['focal', 'Focal length (mm)', 'Auto'], ['sensor', 'Sensor width (mm)', 'Auto'],
       ['ra', 'RA (degrees)', ''], ['dec', 'Dec (degrees)', ''], ['radius', 'Radius (degrees)', '60']]
        .map(function (f) {
          return '<label style="display:block">' + f[1] + ' <input style="width:8em" type="number" step="any" name="' +
            f[0] + '" placeholder="' + f[2] + '"></label>';
        }).join('') + '</details>';
    var group = {};
    fields.forEach(function (name) { group[name] = root.querySelector('[name="' + name + '"]'); });
    return group;
  }
  function update(name, value, source) {
    groups.forEach(function (g) { if (g !== source) g[name].value = value; });
    if (name === 'solver') notify(value === 'native');
  }
  function init(onChange) {
    notify = onChange;
    groups = Array.prototype.map.call(document.querySelectorAll('[data-solver-options]'), render);
    if (document.getElementById('gal-test-solver')) {
      var gallery = {};
      fields.forEach(function (name) { gallery[name] = document.getElementById('gal-test-' + name); });
      groups.push(gallery);
    }
    groups.forEach(function (group) {
      fields.forEach(function (name) {
        group[name].addEventListener(name === 'solver' ? 'change' : 'input', function () {
          var value = this.value;
          update(name, value, group);
          if (name === 'solver') {
            try { localStorage.setItem(key, value); } catch (_) {}
          }
        });
      });
    });
    var saved;
    try { saved = localStorage.getItem(key); } catch (_) {}
    update('solver', saved === 'native' ? 'native' : 'reference');
    window.addEventListener('storage', function (e) {
      if (e.key === key) update('solver', e.newValue === 'native' ? 'native' : 'reference');
    });
  }
  function options() {
    var g = groups[0];
    var p = {solver: g.solver.value, focal: g.focal.value || 'auto', sensor: g.sensor.value};
    if (g.ra.value || g.dec.value) {
      p.ra = g.ra.value; p.dec = g.dec.value; p.radius = g.radius.value || '60';
    }
    return p;
  }
  function start(mode, apply) {
    var p = options();
    if (apply && p.solver === 'native') return Promise.reject(new Error('Built-in catalogue is solve-only.'));
    return fetch('/api/solve?mode=' + mode + '&apply=' + (apply ? 1 : 0), {
      method: 'POST', cache: 'no-store',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: Object.keys(p).map(function (k) { return k + '=' + encodeURIComponent(p[k]); }).join('&')
    }).then(function (r) {
      if (!r.ok) throw new Error(r.status === 400 ? 'Check focal length, sensor width and RA/Dec hint.' : 'Solve request failed.');
      return r.json();
    }).then(function (r) {
      if (!r.started) throw new Error(r.reason || 'Could not start solve.');
      return r.job;
    });
  }
  function status(st) {
    var name = st.solver === 'native' ? 'Built-in catalogue' : 'Astrometry.net';
    if (st.status === 'running') return name + ' · running (' + st.elapsed_sec + 's)';
    if (st.status === 'idle') return 'Idle';
    if (!st.solution || st.solution.solved !== true) return name + ' · no solution (' + st.status + ')';
    var text = name + ' · solved';
    if (st.solver === 'native') text += ' (solve only)';
    if (st.apply_requested) text += st.status === 'done' ? ' · alignment command completed' : ' · alignment unconfirmed';
    return text;
  }
  // Catalogue rotation and reference WCS roll use different conventions.
  function catalogueDetails(sol) {
    var parts = [];
    if (Number.isFinite(sol.rotation_deg)) parts.push('rotation ' + (Math.abs(sol.rotation_deg) < 0.005 ? 0 : sol.rotation_deg).toFixed(2) + '°');
    if (Number.isFinite(sol.scale_arcsec_per_px)) parts.push('scale ' + sol.scale_arcsec_per_px.toFixed(3) + '″/px');
    if (Number.isFinite(sol.matched_count)) parts.push(sol.matched_count + ' matches');
    return parts.join(' · ');
  }
  return { init: init, options: options, start: start, status: status, catalogueDetails: catalogueDetails };
})();
