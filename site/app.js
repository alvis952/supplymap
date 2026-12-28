// SupplyMap public site: reads data/*.json made by build_site.py. No framework, no build step.
// Routes live in the hash: #<industry>, #<industry>/companies, #<industry>/c/<name>, #<industry>/news, #oil-gas-shipping/tankers
{
const COLORS = ['#3d6fd8', '#1c9c8c', '#6b55d6', '#c77d14', '#e4634a', '#2f8f4e', '#b4447a'];
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const CUR = {USD:'$',EUR:'€',GBP:'£',JPY:'¥',CNY:'¥',KRW:'₩',TWD:'NT$',HKD:'HK$',INR:'₹',BRL:'R$',CAD:'C$',AUD:'A$'};
// Ticker suffix (Yahoo style) -> TradingView exchange
const TV = {T:'TSE',KS:'KRX',KQ:'KRX',TW:'TWSE',HK:'HKEX',SS:'SSE',SZ:'SZSE',AS:'EURONEXT',PA:'EURONEXT',BR:'EURONEXT',
  DE:'XETR',MI:'MIL',SW:'SIX',L:'LSE',CO:'OMXCOP',OL:'OSL',ST:'OMXSTO',SR:'TADAWUL',NS:'BSE',TO:'TSX',MC:'BME',AX:'ASX'};
const app = document.getElementById('app'), tabsEl = document.getElementById('tabs');
const cache = {};
let menu = [], sel = {}, lastId = '';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeUrl = u => /^https?:\/\//i.test(u || '') ? esc(u) : '#';
const get = async p => { if (!cache[p]) cache[p] = fetch(p).then(r => { if (!r.ok) throw new Error(p + ' ' + r.status); return r.json(); }); return cache[p]; };
const go = h => { location.hash = h; };

function money(v, cur) {
  if (v === null || v === undefined) return 'n/a';
  const a = Math.abs(v), s = v < 0 ? '−' : '', p = CUR[cur] || (cur + ' ');
  return s + p + (a >= 1e12 ? (a/1e12).toFixed(2) + 'T' : a >= 1e9 ? (a/1e9).toFixed(a >= 1e11 ? 0 : 1) + 'B' : a >= 1e6 ? (a/1e6).toFixed(0) + 'M' : a.toFixed(0));
}
const pct = (a, b) => b ? (a - b) / Math.abs(b) * 100 : null;
const pctText = x => (x >= 0 ? '+' : '−') + Math.abs(x).toFixed(Math.abs(x) < 10 ? 1 : 0) + '%';
const endLabel = (e, long) => { const [y, m, d] = e.split('-').map(Number); return long ? `${MON[m-1]} ${d}, ${y}` : `${MON[m-1]} '${String(y).slice(2)}`; };
const initials = n => n.replace(/[^A-Za-z0-9 &]/g, '').split(/\s+/).filter(Boolean).map(w => w[0]).join('').slice(0, 2).toUpperCase() || n.slice(0, 2);
function badge(c, size) {
  const st = `width:${size}px;height:${size}px;font-size:${Math.round(size * .4)}px`;
  return c.logo ? `<span class="mono img" style="${st}" aria-hidden="true"><img src="${esc(c.logo)}" alt="" loading="lazy"></span>`
                : `<span class="mono" style="${st};background:${COLORS[c.col]}" aria-hidden="true">${esc(initials(c.name))}</span>`;
}
const symbolText = c => c.ticker ? 'Stock symbol: ' + esc(c.ticker) : c.agency ? 'Government agency' : 'Private, no stock symbol';
// map label: US ticker as is; otherwise the name if short, else the ticker without its exchange suffix
const label = c => !c.ticker ? c.name : !c.ticker.includes('.') ? c.ticker : c.name.length <= 12 ? c.name : c.ticker.split('.')[0];

// ---------- prices: shown in US dollars, with the home-exchange price underneath ----------
const usd = (v, cur, fx) => v === null || v === undefined ? null : cur === 'USD' ? v : fx && fx[cur] ? v * fx[cur] : null;
function fmtPrice(v, cur) {
  if (cur === 'GBp') return Math.round(v).toLocaleString('en-US') + 'p';
  const d = Math.abs(v) >= 1000 ? 0 : 2;
  return (CUR[cur] || cur + ' ') + v.toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
}
function priceOf(I, c) {
  const q = c.ticker && I.quotes && I.quotes[c.ticker];
  if (!q) return null;
  const u = usd(q.price, q.currency, I.fx);
  return {big: u !== null ? fmtPrice(u, 'USD') : fmtPrice(q.price, q.currency),
          small: q.currency !== 'USD' && u !== null ? fmtPrice(q.price, q.currency) + ' on its home exchange' : ''};
}
function dayOf(I, c) {
  if (!c.ticker) return {txt: c.agency ? 'Government agency' : 'Private company', cls: 'flat-t'};
  const q = I.quotes && I.quotes[c.ticker];
  if (!q || q.change_pct === null || q.change_pct === undefined) return {txt: 'No price today', cls: 'flat-t'};
  const up = q.change_pct >= 0;
  return {txt: (up ? '▲ ' : '▼ ') + Math.abs(q.change_pct).toFixed(2) + '% today', cls: up ? 'up-t' : 'down-t'};
}

// ---------- watchlist: saved in this browser, and to the account when signed in ----------
const WKEY = 'supplymap.watch';
const watchList = () => { try { return JSON.parse(localStorage.getItem(WKEY)) || []; } catch (e) { return []; } };
const saveWatch = l => { try { localStorage.setItem(WKEY, JSON.stringify(l)); } catch (e) { /* private mode: not saved */ } };
const isWatched = (id, name) => watchList().some(w => w.id === id && w.name === name);
function toggleWatch(id, name) {
  const l = watchList(), on = l.some(w => w.id === id && w.name === name);
  saveWatch(on ? l.filter(w => !(w.id === id && w.name === name)) : l.concat([{id, name}]));
  if (window.SMAuth) SMAuth.pushWatch(id, name, !on);
  return !on;
}
async function drawWatch(el) {
  const L = watchList();
  if (watchLocked()) { el.innerHTML = `<div class="row"><h2>Your watchlist</h2></div><div class="box" style="background:#f3f0fd;border:0"><h3 style="margin:0">Watchlists come with Pro</h3><p class="muted" style="margin:6px 0 12px">Pick the companies you care about and follow their price, today's move and news in one place, on every device.</p><a class="btn" href="#pricing">Try Pro free for 14 days</a></div>`; return; }
  const head = `<div class="row"><h2>Your watchlist</h2>${L.length ? `<span class="muted" style="font-size:14px;font-weight:700">${L.length} ${L.length === 1 ? 'company' : 'companies'}, across all industries</span>` : ''}</div>`;
  if (!L.length) { el.innerHTML = head + `<p class="empty">Open any company and tap <b>Watch</b>. It shows up here with its industry, price and today's move. Saved to your account.</p>`; return; }
  const cards = [];
  for (const w of L) {
    const I = await get(`data/${w.id}.json`).catch(() => null), c = I && I.companies.find(x => x.name === w.name);
    if (!c) continue;
    const p = priceOf(I, c), d = dayOf(I, c);
    cards.push(`<div class="wcard"><a class="wn" href="#${esc(w.id)}/c/${encodeURIComponent(c.name)}">${badge(c, 36)}${esc(c.name)}</a>
      <span class="itag">${esc(I.title)}</span>
      <p style="margin:0;display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 8px">${p ? `<b>${esc(p.big)}</b>` : ''}<span class="${d.cls}" style="font-size:13px">${esc(d.txt)}</span></p>
      ${p && p.small ? `<p class="loc">${esc(p.small)}</p>` : ''}
      <button class="x" data-unwatch="${esc(w.id)}|${esc(c.name)}" aria-label="Stop watching ${esc(c.name)}">×</button></div>`);
  }
  el.innerHTML = head + `<div class="wgrid">${cards.join('')}</div>`;
  el.querySelectorAll('[data-unwatch]').forEach(b => b.onclick = () => { const [id, ...n] = b.dataset.unwatch.split('|'); toggleWatch(id, n.join('|')); drawWatch(el); });
}
// Hong Kong codes drop their leading zeros on TradingView (0981.HK -> HKEX:981)
function tvSymbol(t) { const m = /^(.+)\.([A-Z]+)$/.exec(t); if (!m || !TV[m[2]]) return t; return TV[m[2]] + ':' + (m[2] === 'HK' ? m[1].replace(/^0+/, '') : m[1]); }

// ---------- layout of the mind map: one band per stage (3 to 7), at most 6 a row ----------
const mapH = I => 128 * I.columns.length;
function layout(I) {
  const pos = {};
  for (let col = 0; col < I.columns.length; col++) {
    const items = I.companies.filter(c => c.col === col);
    const rows = Math.max(1, Math.ceil(items.length / 6)), per = Math.ceil(items.length / rows);
    const offs = {1: [0], 2: [-26, 26], 3: [-40, 0, 40], 4: [-48, -16, 16, 48]}[Math.min(rows, 4)];
    items.forEach((c, i) => { const r = Math.floor(i / per), j = i % per; pos[c.name] = [350 + j * 112, 64 + col * 128 + offs[Math.min(r, 3)]]; });
  }
  return pos;
}

function groups(I, X) {
  const E = I.edges, out = [];
  const add = (t, list) => list.length && out.push([t, list]);
  add('Gets from', E.filter(e => e[2] === 'supply' && e[1] === X).map(e => [e[0], 'supplies ' + X, e]));
  add('Sells to', E.filter(e => e[2] === 'supply' && e[0] === X).map(e => [e[1], 'buys from ' + X, e]));
  add('Competes with', E.filter(e => e[2] === 'rival' && (e[0] === X || e[1] === X)).map(e => [e[0] === X ? e[1] : e[0], 'competes with ' + X, e]));
  add('Money ties', E.filter(e => e[2] === 'stake' && (e[0] === X || e[1] === X)).map(e => e[0] === X ? [e[1], 'has ' + X + ' as an owner', e] : [e[0], 'owns a piece of ' + X, e]));
  // one row per company, however many sources back the link
  return out.map(([t, list]) => {
    const by = new Map();
    list.forEach(([o, verb, e]) => { if (!by.has(o)) by.set(o, [o, verb, []]); by.get(o)[2].push(e); });
    return [t, [...by.values()]];
  });
}

// ---------- views ----------
function industryChips(I, sub) {
  return `<div class="chips"><span class="muted" style="font-size:14px;font-weight:700;margin-right:4px">Industry</span>${
    (sub ? `<button class="chip" aria-pressed="${I.id === 'all'}" data-go="#all/${sub}">All</button>` : '') +
    menu.map(m => `<button class="chip" aria-pressed="${m.id === I.id}" data-go="#${esc(m.id)}${sub ? '/' + sub : ''}">${esc(m.title)}</button>`).join('')
  }</div>`;
}

// ---------- "All" industries: every company once, every headline once ----------
async function allData() {
  const Is = await Promise.all(menu.map(m => get(`data/${m.id}.json`)));
  const seen = new Set(), rows = [], news = new Map();
  Is.forEach(I => {
    I.companies.forEach(c => { if (!seen.has(c.name)) { seen.add(c.name); rows.push({c, I}); } });
    I.news.forEach(n => { const k = n[4] || n[1]; if (!news.has(k)) news.set(k, {n, I}); else { const o = news.get(k); o.n = o.n.slice(); o.n[2] = [...new Set(o.n[2].concat(n[2]))]; } });
  });
  return {id: 'all', title: 'All industries', rows, byId: Object.fromEntries(Is.map(x => [x.id, x])), news: [...news.values()].sort((a, b) => a.n[0] < b.n[0] ? 1 : -1)};
}

// ---------- ranking: size from the last four quarters, in US dollars ----------
function yearly(I, c, key) {
  const F = I.financials && I.financials[c.name];
  if (!F || !F.quarters || F.quarters.length < 4) return null;
  const Q = F.quarters.slice(-4); if (Q.some(q => q[key] === null || q[key] === undefined)) return null;
  const r = F.currency === 'USD' ? 1 : I.fx && I.fx[F.currency]; if (!r) return null;
  return Q.reduce((a, q) => a + q[key], 0) * r;
}
const SORTS = {
  name: ['A to Z', null],
  revenue: ['Biggest by sales', ({c, I}) => yearly(I, c, 'revenue')],
  profit: ['Biggest by profit', ({c, I}) => yearly(I, c, 'net_income')],
  today: ["Today's move", ({c, I}) => { const q = c.ticker && I.quotes && I.quotes[c.ticker]; return q && q.change_pct !== null && q.change_pct !== undefined ? q.change_pct : null; }],
};

// ---------- spreadsheet download: every link on a map, with its source (opens in Excel or Google Sheets) ----------
function downloadCsv(I) {
  const cell = v => { v = String(v ?? ''); if (/^[=+\-@]/.test(v)) v = "'" + v; return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
  const kind = {supply: 'supplies', rival: 'competes with', stake: 'owns a stake in'};
  const col = Object.fromEntries(I.companies.map(c => [c.name, c]));
  const rows = [['From', 'From ticker', 'From stage', 'Relationship', 'To', 'To ticker', 'To stage', 'Detail', 'Source', 'Source link']].concat(
    I.edges.map(e => [e[0], (col[e[0]] || {}).ticker, I.columns[(col[e[0]] || {}).col], kind[e[2]] || e[2], e[1], (col[e[1]] || {}).ticker, I.columns[(col[e[1]] || {}).col], e[3], e[4], e[5]]));
  const blob = new Blob(['\ufeff' + rows.map(r => r.map(cell).join(',')).join('\r\n')], {type: 'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = `SupplyMap ${I.title} ${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

const gated = () => window.SMAuth && SMAuth.gating() && !SMAuth.isPro();
const locked = I => gated() && I.id !== 'ai-chips';
const watchLocked = () => gated();

function viewMap(I, pick) {
  const i = menu.findIndex(m => m.id === I.id), prev = menu[(i - 1 + menu.length) % menu.length], next = menu[(i + 1) % menu.length];
  app.innerHTML = `<div class="carousel">
      <button class="side" data-go="#${esc(prev.id)}">${esc(prev.title)}</button>
      <button class="arrow" data-go="#${esc(prev.id)}" aria-label="Previous industry: ${esc(prev.title)}">‹</button>
      <h1>${esc(I.title)}</h1>
      <button class="arrow" data-go="#${esc(next.id)}" aria-label="Next industry: ${esc(next.title)}">›</button>
      <button class="side" data-go="#${esc(next.id)}">${esc(next.title)}</button></div>
    <p class="car-sub">${I.companies.length} companies in ${I.columns.length} stages, ${I.edges.length} checked links</p>
    <div class="bmhost" id="bm"></div>
    <p class="dl-row"><button class="btn ghost" id="dl">Download spreadsheet (${I.edges.length} links)</button></p>
    <section class="watch" id="watch"></section>`;
  app.querySelector('#dl').onclick = () => {
    if (window.SMAuth && SMAuth.gating() && !SMAuth.isPro()) { go('#pricing'); return; }
    downloadCsv(I);
  };
  const P = pick && I.companies.find(c => c.name === pick);
  SMBubbles.mount(app.querySelector('#bm'), I, {dayOf: c => dayOf(I, c), priceOf: c => priceOf(I, c), badge, stage: P ? P.col : -1, pick: P ? P.name : ''});
  if (P) app.querySelector('#bm').scrollIntoView({block: 'center'});
  drawWatch(app.querySelector('#watch'));
}

let sortBy = 'name';
function viewList(I, q = '') {
  const rows = I.rows || I.companies.map(c => ({c, I}));
  const draw = () => {
    const s = q.trim().toLowerCase(), f = SORTS[sortBy][1];
    let list = rows.filter(({c}) => !s || (c.name + ' ' + c.role + ' ' + c.ticker).toLowerCase().includes(s));
    if (f) list = list.map(r => [r, f(r)]).sort((a, b) => (b[1] ?? -Infinity) - (a[1] ?? -Infinity)).map(x => Object.assign({v: x[1]}, x[0]));
    const val = r => !f ? '' : r.v === null || r.v === undefined ? '<small class="rk muted">No data</small>'
      : sortBy === 'today' ? `<small class="rk ${r.v >= 0 ? 'up-t' : 'down-t'}">${r.v >= 0 ? '▲' : '▼'} ${Math.abs(r.v).toFixed(2)}% today</small>`
      : `<small class="rk ${r.v < 0 ? 'down-t' : ''}">${esc(money(r.v, 'USD'))} ${sortBy === 'revenue' ? 'sales' : r.v < 0 ? 'loss' : 'profit'}, last 12 months</small>`;
    app.querySelector('.grid').innerHTML = list.map((r, i) => `<a class="card" href="#${esc(r.I.id)}/c/${encodeURIComponent(r.c.name)}">${f ? `<span class="rank">${i + 1}</span>` : ''}${badge(r.c, 40)}<span><b>${esc(r.c.name)}</b><small>${esc(r.c.role)}</small><small>${r.c.ticker ? esc(r.c.ticker) : r.c.agency ? 'Agency' : 'Private'} · ${I.id === 'all' ? esc(r.I.title) : esc(r.I.columns[r.c.col])}</small>${val(r)}</span></a>`).join('') || '<p class="muted">No company matches.</p>';
  };
  app.innerHTML = `${industryChips(I, 'companies')}<h1>${esc(I.title)}: ${rows.length} companies</h1>
    <div class="finders"><p style="margin:0;flex:1 1 260px"><label for="q" class="muted" style="display:block;font-weight:700;font-size:14px;margin-bottom:6px">Find a company</label><input id="q" class="search" type="search" placeholder="Name, ticker or what it does" value="${esc(q)}"></p>
    <p style="margin:0"><label for="sort" class="muted" style="display:block;font-weight:700;font-size:14px;margin-bottom:6px">Ranking</label><select id="sort" class="search sortsel">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}" ${k === sortBy ? 'selected' : ''}>${esc(v[0])}</option>`).join('')}</select></p></div>
    ${'<p class="muted" style="font-size:13px;margin:8px 0 0">Sales and profit add up the last four quarters, in US dollars. Not investment advice.</p>'}<div class="grid"></div>`;
  app.querySelector('#q').oninput = e => { q = e.target.value; draw(); };
  app.querySelector('#sort').onchange = e => { sortBy = e.target.value; draw(); };
  draw();
}

function finBox(F, fx) {
  if (!F || !F.quarters || !F.quarters.length) return `<section class="box"><h2>Revenue and profit</h2><p class="muted" style="margin:8px 0 0">No quarterly numbers for this company yet.</p></section>`;
  const rate = F.currency !== 'USD' && fx && fx[F.currency] ? fx[F.currency] : null;
  const rcur = F.currency, loc = v => rate && v !== null && v !== undefined ? `<p class="loc">${esc(money(v, rcur))} reported</p>` : '';
  if (rate) F = Object.assign({}, F, {currency: 'USD', reported: F.currency, quarters: F.quarters.map(q => ({end: q.end, revenue: q.revenue === null ? null : q.revenue * rate, net_income: q.net_income === null ? null : q.net_income * rate, raw: q}))});
  const Q = F.quarters, L = Q[Q.length - 1], cur = F.currency, yo = Q.length >= 5 ? Q[Q.length - 5] : null, pr = Q.length >= 2 ? Q[Q.length - 2] : null;
  const ref = yo || pr, refName = yo ? 'same quarter last year' : 'previous quarter';
  const rc = ref ? pct(L.revenue, ref.revenue) : null, ni = L.net_income, m = ni !== null && L.revenue ? ni / L.revenue * 100 : null;
  let note = '';
  if (ni !== null && ref && ref.net_income !== null) note = ni >= 0 && ref.net_income > 0 ? pctText(pct(ni, ref.net_income)) + ' vs ' + refName : ni >= 0 ? 'Up from a loss in the ' + refName : ref.net_income >= 0 ? 'Down from a profit in the ' + refName : 'Also a loss in the ' + refName;
  let mx = 0, mn = 0; Q.forEach(q => { mx = Math.max(mx, q.revenue || 0, q.net_income || 0); mn = Math.min(mn, q.net_income || 0); });
  const H = 150, down = Math.min(70, Math.round(H * -mn / (mx || 1))), px = v => Math.round(H * Math.abs(v || 0) / (mx || 1));
  const bars = Q.map(q => { const n = q.net_income || 0;
    return `<div class="bar" title="${esc(endLabel(q.end, true))}: revenue ${esc(money(q.revenue, cur))}, ${n >= 0 ? 'profit' : 'loss'} ${esc(money(q.net_income, cur))}">
      <div class="up"><span class="r" style="height:${px(q.revenue)}px"></span><span class="p" style="height:${n > 0 ? Math.max(2, px(n)) : 0}px"></span></div>
      <div class="base"></div><div class="down" style="height:${down}px"><span></span><span class="l" style="height:${n < 0 ? Math.min(down, Math.max(2, px(n))) : 0}px"></span></div>
      <p class="lab">${esc(endLabel(q.end))}</p><p class="ni ${n >= 0 ? 'good-t' : 'bad-t'}">${q.net_income === null ? '' : esc(money(q.net_income, cur))}</p></div>`; }).join('');
  const tone = x => x === null ? '' : x >= 0 ? 'good-t' : 'bad-t';
  return `<section class="box"><div class="row"><h2>Revenue and profit</h2><span class="muted" style="font-size:14px;font-weight:700">Latest quarter ended ${esc(endLabel(L.end, true))}</span></div>
    <div class="tiles">
      <div class="tile"><p class="k">Revenue</p><p class="v">${esc(money(L.revenue, cur))}</p>${L.raw ? loc(L.raw.revenue) : ''}<p class="n ${tone(rc)}">${rc === null ? '' : pctText(rc) + ' vs ' + refName}</p></div>
      <div class="tile ${ni === null ? '' : ni >= 0 ? 'good' : 'bad'}"><p class="k">${ni === null ? 'Net income' : ni >= 0 ? 'Profit' : 'Loss'}</p><p class="v ${tone(ni)}">${esc(money(ni, cur))}</p>${L.raw ? loc(L.raw.net_income) : ''}<p class="n muted" style="font-weight:600">${esc(note)}</p></div>
      <div class="tile"><p class="k">Profit margin</p><p class="v ${tone(m)}">${m === null ? 'n/a' : (m < 0 ? '−' : '') + Math.abs(m).toFixed(1) + '%'}</p><p class="n muted" style="font-weight:600">kept from each dollar of sales</p></div>
    </div>
    <div class="bars">${bars}</div>
    <div class="key"><span><i style="background:var(--rev)"></i>Revenue</span><span><i style="background:var(--good-bar)"></i>Profit</span><span><i style="background:var(--bad-bar)"></i>Loss</span><span>Quarters are named by the month they ended. Source: <a href="${safeUrl(F.url)}" target="_blank" rel="noopener">${esc(F.source)}</a>${F.reported ? `. Shown in US dollars at today's rate; reported in ${esc(F.reported)}` : ''}</span></div></section>`;
}

// exchanges the free TradingView widget shows (checked Dec 27, 2026); Reliance works through Bombay, not NSE
const TV_SHOWS = new Set(['AS','PA','BR','DE','MI','SW','CO','MC','AX','SS','SZ','NS']);
// our own one-year chart, for exchanges TradingView's free widget won't show (Korea, Taiwan, ...)
function ownChart(el, c, h, fx) {
  const v = h.c, n = v.length, lo = Math.min(...v), hi = Math.max(...v), W = 600, H = 170, pad = (hi - lo) * 0.08 || 1;
  const x = i => (i / (n - 1) * W).toFixed(1), y = p => (H - (p - lo + pad) / (hi - lo + 2 * pad) * H).toFixed(1);
  const line = v.map((p, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(p)).join(' '), up = v[n - 1] >= v[0], col = up ? '#1f9d55' : '#d64541';
  const chg = (v[n - 1] / v[0] - 1) * 100, r = h.currency !== 'USD' && fx && fx[h.currency];
  const d0 = new Date(h.t0 * 1000), from = MON[d0.getUTCMonth()] + ' ' + d0.getUTCFullYear();
  el.innerHTML = `<div class="row"><h2>Share price, last 12 months</h2><span class="muted" style="font-size:14px;font-weight:700">${esc(c.ticker)}</span></div>
    <p style="margin:8px 0 0" class="${up ? 'up-t' : 'down-t'}">${up ? '▲' : '▼'} ${Math.abs(chg).toFixed(1)}% in 12 months</p>
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(c.name)} share price over the last 12 months, ${up ? 'up' : 'down'} ${Math.abs(chg).toFixed(0)}%" style="display:block;width:100%;height:220px;margin-top:10px">
      <path d="${line} L${W} ${H} L0 ${H} Z" fill="${col}" fill-opacity=".1"/><path d="${line}" fill="none" stroke="${col}" stroke-width="2.2" vector-effect="non-scaling-stroke"/></svg>
    <div style="display:flex;justify-content:space-between;font-size:13px" class="muted"><span>${from}</span><span>Now</span></div>
    <p class="muted" style="font-size:13px;margin:6px 0 0">Weekly closes in ${esc(h.currency)}${r ? `: low ${esc(fmtPrice(lo, h.currency))} (${esc(fmtPrice(lo * r, 'USD'))}), high ${esc(fmtPrice(hi, h.currency))} (${esc(fmtPrice(hi * r, 'USD'))})` : `: low ${esc(fmtPrice(lo, h.currency))}, high ${esc(fmtPrice(hi, h.currency))}`}. Source: Yahoo Finance.</p>`;
}

function chart(el, c, I) {
  const h = I && I.history && I.history[c.ticker];
  if (c.ticker && c.ticker.includes('.') && h && !TV_SHOWS.has(c.ticker.split('.').pop())) { ownChart(el, c, h, I.fx); return; }
  if (!c.ticker) { el.innerHTML = `<h2>Share price</h2><p class="muted" style="margin:8px 0 0">${esc(c.name)} has no stock symbol, so there is no share price to chart.</p>`; return; }
  el.innerHTML = `<div class="row"><h2>Share price</h2><span class="muted" style="font-size:14px;font-weight:700">${esc(c.ticker)}</span></div><div class="tv"><div class="tradingview-widget-container" style="height:100%;width:100%"><div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div></div></div>`;
  const s = document.createElement('script');
  s.src = 'https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js'; s.async = true;
  s.textContent = JSON.stringify({autosize: true, symbol: tvSymbol(c.ticker), interval: 'D', range: '12M', timezone: 'Etc/UTC', theme: 'light', style: '3',
    locale: 'en', allow_symbol_change: false, hide_side_toolbar: true, hide_volume: true, save_image: false, support_host: 'https://www.tradingview.com'});
  el.querySelector('.tradingview-widget-container').appendChild(s);
}

function localTime(t) {
  const d = new Date(t);
  if (isNaN(d)) return t.slice(0, 10);
  const now = new Date(), same = d.toDateString() === now.toDateString();
  const hm = d.toLocaleTimeString(undefined, {hour: 'numeric', minute: '2-digit'});
  return (same ? 'Today' : d.toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: d.getFullYear() === now.getFullYear() ? undefined : 'numeric'})) + ', ' + hm;
}
// items: [news row, industry] pairs
function newsList(items) {
  return items.length ? items.map(([n, I]) => {
    const by = Object.fromEntries(I.companies.map(c => [c.name, c]));
    return `<article><p class="date"><time datetime="${esc(n[0])}" title="Your local time">${esc(localTime(n[0]))}</time></p><p class="t"><a href="${safeUrl(n[4])}" target="_blank" rel="noopener">${esc(n[1])}</a></p><p class="date" style="font-weight:600">${esc(n[3])}</p>${
    n[2].length ? `<div class="ntags">${n[2].map(t => `<a class="ntag" href="#${esc(I.id)}/c/${encodeURIComponent(t)}">${by[t] ? badge(by[t], 20) : ''}${esc(t)}</a>`).join('')}</div>` : ''}</article>`; }).join('')
    : '<p class="muted">No news in the last few weeks.</p>';
}

// ---------- connections as a picture: suppliers → company → customers, rivals and owners below ----------
const CONN_SIDE = {'Gets from': 'in', 'Sells to': 'out', 'Competes with': 'rival', 'Money ties': 'stake'};
function connVisual(I, name, G) {
  if (!G.length) return '<section class="box"><h2>Connections</h2><p class="muted">No connections checked yet. They appear as filings name them.</p></section>';
  const by = Object.fromEntries(I.companies.map(c => [c.name, c])), g = Object.fromEntries(G);
  const chip = (t, i, [o]) => { const c = by[o] || {name: o, col: 0}; return `<button class="cchip${t === 'Competes with' ? ' rival' : ''}" data-g="${esc(t)}" data-i="${i}" aria-haspopup="dialog">${badge(c, 30)}<span>${esc(o)}</span></button>`; };
  const col = (t, label) => `<div class="ccol"><h3>${label} <small>${(g[t] || []).length}</small></h3><div class="cchips">${(g[t] || []).map((x, i) => chip(t, i, x)).join('') || '<p class="muted" style="margin:0;font-size:14px">None found yet</p>'}</div></div>`;
  const arrow = '<div class="carrow" aria-hidden="true"><svg viewBox="0 0 40 16" width="40" height="16"><path d="M2 8h32M28 2l7 6-7 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></div>';
  const row = (t, label) => g[t] ? `<div class="crow${t === 'Competes with' ? ' rivals' : ''}"><h3>${label} <small>${g[t].length}</small></h3><div class="cchips">${g[t].map((x, i) => chip(t, i, x)).join('')}</div></div>` : '';
  const c = by[name];
  return `<section class="box conn2"><h2>Connections</h2><p class="muted" style="margin:4px 0 16px;font-size:14px">Tap a company to see the link and its source.</p>
    <div class="cflow">${col('Gets from', 'Buys from')}${arrow}<div class="ccenter">${badge(c, 52)}<b>${esc(name)}</b><small>${esc(I.columns[c.col])}</small></div>${arrow}${col('Sells to', 'Sells to')}</div>
    ${row('Competes with', 'Competes with')}${row('Money ties', 'Ownership ties')}
    <div class="cpop" role="dialog" aria-modal="false" hidden></div></section>`;
}
function wireConn(root, I, name) {
  const pop = root.querySelector('.cpop'); if (!pop) return;
  const G = Object.fromEntries(groups(I, name)), by = Object.fromEntries(I.companies.map(c => [c.name, c]));
  let openBtn = null;
  const close = () => { pop.hidden = true; if (openBtn) openBtn.setAttribute('aria-expanded', 'false'); openBtn = null; };
  root.querySelectorAll('.cchip').forEach(b => b.onclick = e => {
    e.stopPropagation();
    if (openBtn === b) { close(); return; }
    const [o, verb, es] = G[b.dataset.g][+b.dataset.i], c = by[o] || {name: o, col: 0};
    const p = priceOf(I, c), d = dayOf(I, c);
    pop.innerHTML = `<button class="x" aria-label="Close">×</button>
      <div style="display:flex;gap:12px;align-items:center">${badge(c, 44)}<div><small class="muted" style="font-weight:700">${c.ticker ? esc(c.ticker) : c.agency ? 'Agency' : 'Private'}</small><div style="font:800 20px/1.1 Nunito,sans-serif">${esc(o)}</div></div></div>
      ${p ? `<p style="margin:10px 0 0"><b style="font-size:18px">${esc(p.big)}</b> <span class="${d.cls}" style="font-weight:700">${esc(d.txt)}</span></p>` : ''}
      <p style="margin:10px 0 0;font-weight:700">${esc(o)} ${esc(verb)}</p>
      ${es.map(x => `<p class="d">${esc(x[3])}${x[6] ? ' (estimate)' : ''} · <a href="${safeUrl(x[5])}" target="_blank" rel="noopener">${esc(x[4])}</a></p>`).join('')}
      ${by[o] ? `<a class="btn ghost" style="margin-top:12px" href="#${esc(I.id)}/c/${encodeURIComponent(o)}">Open ${esc(o)} →</a>` : ''}`;
    pop.setAttribute('aria-label', o);
    pop.hidden = false; openBtn = b; b.setAttribute('aria-expanded', 'true');
    // sit under the tapped company (a sheet at the bottom on phones, via CSS)
    const r = b.getBoundingClientRect(), R = pop.parentElement.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left - R.left, R.width - pop.offsetWidth - 8)) + 'px';
    pop.style.top = (r.bottom - R.top + 8) + 'px';
    pop.querySelector('.x').onclick = close;
  });
  pop.onclick = e => e.stopPropagation();
  const off = () => close(); document.addEventListener('click', off);
  const esc_ = e => { if (e.key === 'Escape') close(); }; document.addEventListener('keydown', esc_);
  window.addEventListener('hashchange', () => { document.removeEventListener('click', off); document.removeEventListener('keydown', esc_); }, {once: true});
}

// ---------- news: last 30 days, 20 a page, numbered pages that swap only the list ----------
const NEWS_DAYS = 30, PER_PAGE = 20;
async function monthNews(I) {
  const ids = I.id === 'all' ? menu.map(m => m.id) : [I.id];
  const lists = await Promise.all(ids.map(id => get(`data/${id}.news.json`).catch(() => null)));
  const cutoff = new Date(Date.now() - NEWS_DAYS * 864e5).toISOString().slice(0, 16) + 'Z';
  const seen = new Map();
  for (let k = 0; k < ids.length; k++) {
    const Ik = I.id === 'all' ? (I.byId[ids[k]] || I) : I, L = lists[k] || (I.id === 'all' ? [] : I.news);
    for (const n of L) {
      if (n[0] < cutoff) continue;
      const key = n[4] || n[1];
      if (!seen.has(key)) seen.set(key, [n, Ik]);
      else { const o = seen.get(key); o[0] = o[0].slice(); o[0][2] = [...new Set(o[0][2].concat(n[2]))]; }
    }
  }
  return [...seen.values()].sort((a, b) => a[0][0] < b[0][0] ? 1 : -1);
}
function pager(box, items, label) {
  const pages = Math.max(1, Math.ceil(items.length / PER_PAGE));
  const nums = p => { const out = [], add = x => out.includes(x) || out.push(x);
    [1, p - 1, p, p + 1, pages].filter(x => x >= 1 && x <= pages).sort((a, b) => a - b).forEach((x, i, a) => { if (i && x - a[i - 1] > 1) out.push('…'); add(x); });
    return out; };
  const show = (p, focus) => {
    const from = (p - 1) * PER_PAGE;
    box.querySelector('.nlist').innerHTML = items.length ? newsList(items.slice(from, from + PER_PAGE)) : `<p class="muted">No ${label} news in the last ${NEWS_DAYS} days.</p>`;
    box.querySelector('.ncount').textContent = items.length ? `${from + 1}–${Math.min(from + PER_PAGE, items.length)} of ${items.length} stories from the last ${NEWS_DAYS} days` : '';
    box.querySelector('.npages').innerHTML = pages < 2 ? '' :
      `<button class="pg" data-p="${p - 1}" ${p === 1 ? 'disabled' : ''} aria-label="Newer stories">‹</button>` +
      nums(p).map(x => x === '…' ? '<span class="pgdots">…</span>' : `<button class="pg" data-p="${x}" ${x === p ? 'aria-current="page"' : ''} aria-label="Page ${x}">${x}</button>`).join('') +
      `<button class="pg" data-p="${p + 1}" ${p === pages ? 'disabled' : ''} aria-label="Older stories">›</button>`;
    box.querySelectorAll('.pg[data-p]').forEach(b => b.onclick = () => show(+b.dataset.p, true));
    if (focus) { box.scrollIntoView({block: 'start', behavior: 'smooth'}); }
  };
  box.innerHTML = '<p class="ncount muted" style="font-size:14px;margin:0 0 10px"></p><div class="news nlist"></div><nav class="npages" aria-label="News pages"></nav>';
  show(1, false);
}

function viewCompany(I, name) {
  const c = I.companies.find(x => x.name === name);
  if (!c) { app.innerHTML = `<p>That company isn't on the ${esc(I.title)} map. <a href="#${esc(I.id)}/companies">See all companies</a></p>`; return; }
  sel[I.id] = name;
  const G = groups(I, name), facts = I.facts.filter(f => f[0] === name);
  app.innerHTML = `<a href="#${esc(I.id)}/companies" style="font-weight:700;text-decoration:none">← All ${esc(I.title)} companies</a>
  <div class="head"><div><div style="display:flex;align-items:center;gap:14px">${badge(c, 56)}<h1>${esc(c.name)}</h1></div>
    <p style="margin:6px 0 0;font-size:18px">${esc(c.role)}</p>
    <p style="margin:10px 0 0;display:flex;flex-wrap:wrap;gap:8px"><span class="tag" style="background:${COLORS[c.col]}">${esc(I.columns[c.col])}</span><span class="sym">${symbolText(c)}</span></p></div>
    <div style="display:flex;flex-wrap:wrap;gap:8px"><button class="btn ${isWatched(I.id, name) ? 'watching' : ''}" id="watchbtn" aria-pressed="${isWatched(I.id, name)}">${watchLocked() ? 'Watch · Pro' : isWatched(I.id, name) ? 'Watching ✓' : 'Watch'}</button><a class="btn ghost" href="#${esc(I.id)}/map/${encodeURIComponent(name)}">See it on the map</a></div></div>
  ${(() => { const p = priceOf(I, c), d = dayOf(I, c); return p ? `<div class="quote"><b>${esc(p.big)}</b><span class="${d.cls}">${esc(d.txt)}</span>${p.small ? `<span class="loc">${esc(p.small)}</span>` : ''}</div>` : ''; })()}
  <section class="box" id="chart"></section>
  ${finBox(I.financials[name], I.fx)}
  ${facts.length ? `<section class="box"><h2>Key facts</h2>${facts.map(f => `<p style="margin:10px 0 0">${esc(f[1])}. <a href="${safeUrl(f[3])}" target="_blank" rel="noopener" style="font-size:13px">${esc(f[2])}</a></p>`).join('')}</section>` : ''}
  ${locked(I) ? `<section class="box locked" style="padding:26px 20px"><h2 style="margin-top:0">${G.reduce((a, g) => a + g[1].length, 0)} connections, each with its source</h2><p class="muted">Who ${esc(name)} buys from, sells to and competes with is part of Pro. The AI chips map stays free.</p><p><a class="btn" href="#pricing">See Pro</a></p></section>` : connVisual(I, name, G)}
  <h2 style="margin:26px 0 10px">News</h2><div id="cnews"><p class="muted">Loading news…</p></div>`;
  wireConn(app, I, name);
  monthNews(I).then(L => { const box = app.querySelector('#cnews'); if (box) pager(box, L.filter(([n]) => n[2].includes(name)), name); });
  chart(app.querySelector('#chart'), c, I);
  const wb = app.querySelector('#watchbtn');
  wb.onclick = () => { if (watchLocked()) { go('#pricing'); return; } const on = toggleWatch(I.id, name); wb.textContent = on ? 'Watching ✓' : 'Watch'; wb.classList.toggle('watching', on); wb.setAttribute('aria-pressed', on); };
}

function viewNews(I) {
  app.innerHTML = `${industryChips(I, 'news')}<h1>${esc(I.title)} news</h1><p class="muted" style="margin:8px 0 18px">Headlines that name a company on the map, newest first, in your local time. Checked every 10 minutes.</p><div id="nbox"><p class="muted">Loading news…</p></div>`;
  app.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  monthNews(I).then(L => { const box = app.querySelector('#nbox'); if (box) pager(box, L, I.title); });
}

async function viewTankers() {
  const T = await get('data/ships.json');
  const ports = Object.entries(T.by_russian_port || {}).sort((a, b) => b[1] - a[1]);
  const total = (T.zones || []).reduce((s, z) => s + z.tankers, 0), loaded = (T.zones || []).reduce((s, z) => s + z.likely_loaded, 0);
  app.innerHTML = `<h1>Tankers on the way to Russia's Baltic oil ports</h1>
  <p class="muted" style="margin:8px 0 0;font-size:18px">${esc(T.area)}. A free snapshot of ship positions, updated ${esc(T.updated)}.</p>
  <div class="big"><div><b>${total}</b>tankers in the area</div><div><b>${esc(T.heading_to_russian_oil_ports)}</b>heading to Russian oil ports</div><div><b>${loaded}</b>sitting deep: likely loaded</div><div><b>${esc(T.no_declared_destination)}</b>no declared destination</div></div>
  <section class="box"><h2>Where they're heading</h2>${ports.map(([p, n]) => `<div style="display:flex;align-items:center;gap:12px;margin-top:12px"><span style="width:120px;font-weight:700">${esc(p)}</span><span style="flex:1;background:var(--soft);border-radius:8px;height:22px"><span style="display:block;height:100%;width:${Math.round(n / (ports[0][1] || 1) * 100)}%;background:#c77d14;border-radius:8px"></span></span><b style="width:36px;text-align:right">${n}</b></div>`).join('')}</section>
  <p class="muted" style="font-size:14px;margin-top:14px">${esc(T.note)} Source: ${esc(T.source)}. Why it matters: these ports ship much of Russia's seaborne crude and fuel, so the count is an early, rough signal of export volumes under sanctions.</p>`;
}

// ---------- plans and legal pages ----------
async function viewPricing() {
  const C = await get('config.json').catch(() => ({}));
  if (window.SMAuth) { await SMAuth.ready; C.pro_checkout_url = SMAuth.checkout(C.pro_checkout_url); C.pro_yearly_checkout_url = SMAuth.checkout(C.pro_yearly_checkout_url); }
  const pro = window.SMAuth && SMAuth.isPro() ? `<span class="btn" aria-disabled="true" style="cursor:default;text-align:center">You're on Pro ✓</span>` : C.pro_checkout_url ? `<a class="btn" href="${safeUrl(C.pro_checkout_url)}" rel="noopener">Get Pro monthly</a>` + (C.pro_yearly_checkout_url ? `<a class="btn" style="margin-top:.5rem" href="${safeUrl(C.pro_yearly_checkout_url)}" rel="noopener">Get Pro yearly ($180)</a>` : '') : `<span class="btn" aria-disabled="true" style="opacity:.6;cursor:default;text-align:center">Opens soon</span>`;
  const team = C.contact_email ? `<a class="btn gold" href="mailto:${esc(C.contact_email)}?subject=SupplyMap%20Team">Book a call</a>` : `<span class="btn gold" aria-disabled="true" style="opacity:.6;cursor:default;text-align:center">Book a call (opens soon)</span>`;
  app.innerHTML = `<h1>Plans</h1><p class="muted" style="font-size:18px;margin:8px 0 0">${C.pro_gating ? 'Start free. Upgrade when you want every industry.' : 'Open beta: everything below is free for now. Paying early supporters keep Pro when it switches on.'}</p>
  <div class="plans">
    <section class="plan"><h2>Free</h2><p class="price">$0<small>forever</small></p><ul><li>The core of the AI chips map</li><li>Share price and quarterly results for every company</li><li>Latest headlines</li><li>Baltic tanker tracker</li></ul><a class="btn ghost" href="#">Open the map</a></section>
    <section class="plan pro"><h2>Pro</h2><p class="price">$19<small>a month, or $180 a year ($15 a month). 14-day free trial.</small></p><ul><li>All 6 industries and every company</li><li>Every connection, with its source</li><li>News for every company</li><li>Watchlist saved to your account, with a daily email when its companies change</li><li>Spreadsheet download of any map</li></ul>${pro}</section>
    <section class="plan team"><h2>Team</h2><p class="price">Let's talk<small>a yearly contract for funds, banks and research desks</small></p><ul><li>Everything in Pro, for your whole team</li><li>Portfolio exposure: the suppliers your holdings share</li><li>Alerts when a company gains or loses a supplier or customer</li><li>Full link history, Slack and Teams alerts, a data feed</li><li>Shared watchlists and notes, priority support</li></ul>${team}</section>
  </div>
  <p class="note" style="text-align:center;margin-top:1.5rem;opacity:.75">For information only, not investment advice. SupplyMap never recommends, buys or sells anything, and portfolio exposure only shows how the companies you enter are connected.</p>`;
}
function viewLegal(kind) {
  const T = {
    terms: ['Terms of use', `<p>Last updated December 28, 2026. SupplyMap has a free plan and paid Pro and Team plans.</p>
      <h2>Not investment advice</h2><p>SupplyMap shows public information: who supplies whom, taken from company filings and public reporting, plus share prices, results and news from free public sources. Nothing here is a recommendation to buy, sell or hold anything. Do your own research and, if you need advice, ask a licensed adviser.</p>
      <h2>Accuracy</h2><p>We check every connection and show its source, but filings and news can be incomplete, out of date or wrong, and prices can be delayed. We don't promise the data is complete or correct, and we aren't liable for decisions made with it.</p>
      <h2>Fair use</h2><p>Use the site and its data for your own research. Don't overload it with automated requests or resell it as your own. Our code and data are on GitHub under their stated terms; prices, charts and news belong to their providers.</p>
      <h2>Paid plans</h2><p>Pro and Team are subscriptions sold through Polar, which takes the payment and adds any tax. New Pro subscriptions start with a 14-day free trial. After it, the plan renews every month or year at the price you signed up for until you cancel.</p>
      <h2>Cancelling and refunds</h2><p>You can cancel at any time, and you keep your plan until the end of the period you paid for. If you ask within 14 days of your first payment, we refund it in full: email <a href="mailto:hello@supplymap.app">hello@supplymap.app</a> from the address you signed up with. Any rights the law in your country gives you still apply.</p>
      <h2>Contact</h2><p><a href="mailto:hello@supplymap.app">hello@supplymap.app</a></p>`],
    privacy: ['Privacy', `<p>Last updated December 27, 2026.</p>
      <h2>If you only visit</h2><p>You don't need an account, and we show no ads and use no tracking cookies. We count visits with Cloudflare Web Analytics, which uses no cookies and does not identify you.</p>
      <h2>If you sign in</h2><p>We keep your email address, your plan and when it ends, your watchlist, whether you want email alerts, and when you joined. We use them to sign you in, show your plan and watchlist, and send the alerts. Your browser also stores your sign-in, so you stay signed in. We don't sell your data.</p>
      <h2>If you pay</h2><p>Polar sells the subscription and handles the payment. We never see your card number. Polar tells us your email, your plan, its dates and a customer number, so we can unlock Pro.</p>
      <h2>Emails</h2><p>We send sign-in links and, if you have Pro or Team and a watchlist, at most one alert email a day. To stop alerts, untick them in your account menu or reply "unsubscribe".</p>
      <h2>Services that help us run the site</h2><p>Supabase stores accounts and watchlists, Resend sends our emails, Polar handles payments, and GitHub hosts the site and runs our daily jobs. GitHub keeps standard server logs such as IP addresses. Fonts load from Google Fonts and many share price charts from TradingView, so those services receive your request when a page loads. Their own privacy policies apply.</p>
      <h2>See or delete your data</h2><p>Email <a href="mailto:hello@supplymap.app">hello@supplymap.app</a> from the address you signed in with. We keep your account data until you ask us to delete it. Polar may have to keep payment records for tax reasons.</p>`]
  }[kind];
  app.innerHTML = `<div class="legal"><h1>${T[0]}</h1>${T[1]}</div>`;
}

// ---------- router ----------
function viewLocked(I) {
  app.innerHTML = `${industryChips(I, '')}<section class="box locked"><h1>${esc(I.title)} is a Pro map</h1>
    <p class="muted" style="font-size:18px">${I.companies.length} companies and ${I.edges.length} sourced links. The AI chips map, every company page and the news stay free.</p>
    <p><a class="btn" href="#pricing">See Pro</a> ${SMAuth.user() ? '' : '<button class="btn ghost" id="signin2">I already have Pro: sign in</button>'}</p></section>`;
  const b = app.querySelector('#signin2'); if (b) b.onclick = () => SMAuth.open();
  app.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
}

async function route() {
  if (!menu.length) menu = await get('data/industries.json');
  if (!lastId) lastId = menu[0].id;
  const parts = decodeURIComponent(location.hash.slice(1)).split('/');
  const tabs = (id, sub) => {
    const views = [['', 'Map'], ['companies', 'Companies'], ['news', 'News']].concat(id === 'oil-gas-shipping' ? [['tankers', 'Tankers']] : []);
    tabsEl.innerHTML = views.map(([k, l]) => `<a class="tab" href="#${esc(id === 'all' && !k ? lastId : id)}${k ? '/' + k : ''}" ${sub !== null && (sub === k || (k === '' && sub === 'map') || (k === 'companies' && sub === 'c')) ? 'aria-current="page"' : ''}>${l}</a>`).join('')
      + `<a class="tab" href="#pricing" ${sub === null && parts[0] === 'pricing' ? 'aria-current="page"' : ''}>Pricing</a>`;
  };
  if (['pricing', 'terms', 'privacy'].includes(parts[0])) {
    tabs(lastId, null);
    if (parts[0] === 'pricing') await viewPricing(); else viewLegal(parts[0]);
    document.title = 'SupplyMap: ' + {pricing: 'Plans', terms: 'Terms of use', privacy: 'Privacy'}[parts[0]];
    scrollTo(0, 0); return;
  }
  if (parts[0] === 'all') {
    const sub = parts[1] === 'news' ? 'news' : 'companies', A = await allData();
    tabs('all', sub); document.title = 'SupplyMap: All industries';
    if (sub === 'news') viewNews(A); else viewList(A);
    app.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
    return;
  }
  const id = menu.some(m => m.id === parts[0]) ? parts[0] : menu[0].id, sub = parts[1] || '';
  lastId = id;
  const I = await get(`data/${id}.json`);
  tabs(id, sub);
  document.title = `SupplyMap: ${I.title}`;
  if (sub === 'map') viewMap(I, parts.slice(2).join('/'));
  else if (sub === 'companies') viewList(I);
  else if (sub === 'c') viewCompany(I, parts.slice(2).join('/'));
  else if (sub === 'news') viewNews(I);
  else if (sub === 'tankers') await viewTankers();
  else if (window.SMAuth && SMAuth.gating() && id !== 'ai-chips' && !SMAuth.isPro()) viewLocked(I);
  else viewMap(I);
  app.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  if (sub === 'c') scrollTo(0, 0);
}
addEventListener('hashchange', () => route().catch(fail));
function fail(e) { app.innerHTML = `<p>Couldn't load the map data (${esc(e.message)}). Try reloading.</p>`; }
if (window.SMAuth) SMAuth.ready.then(() => { if (SMAuth.gating()) route().catch(fail); });
if (window.SMAuth) SMAuth.onChange(async () => {
  if (SMAuth.user()) saveWatch(await SMAuth.pullWatch(watchList()));
  route().catch(fail);
});
route().catch(fail);
}
