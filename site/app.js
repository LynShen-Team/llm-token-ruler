// Table interactions: corpus switch, currency, older/not-measured filters, column sort.
// The page already contains the default table; this only re-renders it from v1/results.json.
(function () {
  'use strict';
  const R = window.RULER;
  const t = R.i18n;
  const SYM = { CNY: '¥', USD: '$', EUR: '€' };
  const state = { sample: 'zh', cur: R.cur, legacy: false, untested: false, key: 'per1k', dir: 1 };
  let data = null;

  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

  function money(x, cur, approx) {
    if (x === null || x === undefined) return '—';
    if (x === 0) return (SYM[cur] || cur + ' ') + '0';
    const d = x >= 1 ? 2 : x >= 0.1 ? 3 : 4;
    return (approx ? '≈' : '') + (SYM[cur] || cur + ' ') + x.toFixed(d);
  }
  function big(n) {
    if (R.lang === 'zh') return n >= 1e5 ? Math.round(n / 1e4) + ' 万' : n.toLocaleString('en-US');
    return n >= 1e6 ? (n / 1e6).toFixed(2) + 'M' : n.toLocaleString('en-US');
  }
  function metric(m) {
    if (!m.method) return null;
    if (state.sample === 'zh') {
      const z = m.zh;
      return { per1k: z.tokens_per_1k_hanzi, per1m: z.hanzi_per_1m_tokens, cost: z.cost_per_10k_hanzi };
    }
    const x = m.samples[state.sample];
    return { per1k: x.tokens_per_1k_units, per1m: x.units_per_1m_tokens, cost: x.cost_per_10k_units || null };
  }
  function costValue(c, side) {
    if (!c || c[side] === null) return null;
    if (state.cur === 'orig') return c.converted[side].USD; // sort across currencies by USD value
    return state.cur === c.currency ? c[side] : c.converted[side][state.cur];
  }
  function cell(c, side) {
    if (!c || c[side] === null) return '—';
    if (c[side] === 0) return esc(t.free);
    if (state.cur === 'orig' || state.cur === c.currency) return money(c[side], c.currency, false);
    return money(c.converted[side][state.cur], state.cur, true);
  }
  function unitName() {
    if (state.sample === 'zh') return t.units.hanzi;
    const s = data.corpus.find((c) => c.id === state.sample);
    return t.units[s.unit];
  }

  function render() {
    const methods = Object.fromEntries(data.methods.map((m) => [m.id, m]));
    const rows = data.models.filter((m) => (state.legacy || m.status !== 'legacy') && (state.untested || m.method));
    const val = (m) => {
      const x = metric(m);
      if (!x) return null;
      if (state.key === 'per1k') return x.per1k;
      if (state.key === 'per1m') return x.per1m;
      if (state.key === 'in') return costValue(x.cost, 'input');
      if (state.key === 'out') return costValue(x.cost, 'output');
      if (state.key === 'method') return methods[m.method].kind;
      return null;
    };
    rows.sort((a, b) => {
      if (state.key === 'name') return state.dir * a.name.localeCompare(b.name);
      const va = val(a), vb = val(b);
      if (va === null && vb === null) return a.name.localeCompare(b.name);
      if (va === null) return 1;
      if (vb === null) return -1;
      if (va < vb) return -state.dir;
      if (va > vb) return state.dir;
      return a.name.localeCompare(b.name);
    });
    const html = rows.map((m) => {
      const st = t.status[m.status];
      const pname = R.lang === 'zh' ? m.provider_name_zh : m.provider_name;
      const name = `<b>${esc(m.name)}</b>${st ? ` <span class=tag>${esc(st)}</span>` : ''}<div class="small muted">${esc(pname)} · <code>${esc(m.id)}</code></div>`;
      const x = metric(m);
      if (!x) {
        const nm = m.not_measured;
        return `<tr class="nm"><td>${name}</td><td colspan="5" class="muted">${esc(t.nm[nm.reason].replace('{secret}', nm.secret || ''))}</td></tr>`;
      }
      const meth = methods[m.method];
      return `<tr><td>${name}</td><td class="n strong">${x.per1k.toFixed(0)}</td><td class="n">${big(x.per1m)}</td>` +
        `<td class="n">${cell(x.cost, 'input')}</td><td class="n">${cell(x.cost, 'output')}</td>` +
        `<td class="small"><a href="${esc(meth.source.url)}" rel="nofollow">${esc(t.method_kind[meth.kind])}</a></td></tr>`;
    }).join('');
    $('#grid tbody').innerHTML = html;
    const u = unitName();
    const heads = { per1k: t.col_per1k, per1m: t.col_per1m, in: t.col_in, out: t.col_out };
    document.querySelectorAll('#grid th').forEach((th) => {
      const k = th.dataset.k;
      if (heads[k]) th.textContent = heads[k].replace('{unit}', u);
      th.removeAttribute('aria-sort');
      if (k === state.key) th.setAttribute('aria-sort', state.dir > 0 ? 'ascending' : 'descending');
    });
  }

  function update(change) {
    Object.assign(state, change);
    if (data) { render(); return; }
    fetch(R.base + 'v1/results.json').then((r) => r.json()).then((d) => { data = d; render(); });
  }

  $('#corpus').addEventListener('change', (e) => update({ sample: e.target.value }));
  $('#legacy').addEventListener('change', (e) => update({ legacy: e.target.checked }));
  $('#untested').addEventListener('change', (e) => update({ untested: e.target.checked }));
  document.querySelectorAll('.seg button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('.seg button').forEach((x) => x.classList.toggle('on', x === b));
    update({ cur: b.dataset.cur });
  }));
  document.querySelectorAll('#grid th').forEach((th) => th.addEventListener('click', () => {
    const k = th.dataset.k;
    update(k === state.key ? { dir: -state.dir } : { key: k, dir: 1 });
  }));
})();
