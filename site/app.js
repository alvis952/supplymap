// SupplyMap public site: reads data/*.json made by build_site.py. No framework, no build step.
// Routes live in the hash: #<industry>, #<industry>/companies, #<industry>/c/<name>, #<industry>/news, #oil-gas-shipping/tankers
{
const COLORS = ['#3d6fd8', '#1c9c8c', '#6b55d6', '#c77d14', '#e4634a', '#2f8f4e', '#b4447a'];
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const CUR = {USD:'$',EUR:'€',GBP:'£',JPY:'¥',CNY:'¥',KRW:'₩',TWD:'NT$',HKD:'HK$',INR:'₹',BRL:'R$',CAD:'C$',AUD:'A$'};
// Ticker suffix (Yahoo style) -> TradingView exchange
const TV = {T:'TSE',KS:'KRX',KQ:'KRX',TW:'TWSE',HK:'HKEX',SS:'SSE',SZ:'SZSE',AS:'EURONEXT',PA:'EURONEXT',BR:'EURONEXT',
  DE:'XETR',MI:'MIL',SW:'SIX',L:'LSE',CO:'OMXCOP',OL:'OSL',ST:'OMXSTO',SR:'TADAWUL',NS:'NSE',TO:'TSX'};
const app = document.getElementById('app'), tabsEl = document.getElementById('tabs');
const cache = {};
let menu = [], sel = {};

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
const symbolText = c => c.ticker ? 'Stock symbol: ' + esc(c.ticker) : 'Private, no stock symbol';
// map label: US ticker as is; otherwise the name if short, else the ticker without its exchange suffix
const label = c => !c.ticker ? c.name : !c.ticker.includes('.') ? c.ticker : c.name.length <= 12 ? c.name : c.ticker.split('.')[0];
function tvSymbol(t) { const m = /^(.+)\.([A-Z]+)$/.exec(t); return m && TV[m[2]] ? TV[m[2]] + ':' + m[1] : t; }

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
    menu.map(m => `<button class="chip" aria-pressed="${m.id === I.id}" data-go="#${esc(m.id)}${sub ? '/' + sub : ''}">${esc(m.title)}</button>`).join('')
  }</div>`;
}

function viewMap(I) {
  const pos = layout(I), byName = Object.fromEntries(I.companies.map(c => [c.name, c]));
  const S = byName[sel[I.id]] ? sel[I.id] : (I.edges[0] ? I.edges[0][0] : I.companies[0].name);
  const nb = new Set([S]); let sup = '', riv = '', stake = '', tree = '';
  const H = mapH(I), mid = H / 2;
  for (let i = 0; i < I.columns.length; i++) { const cy = 64 + i * 128; tree += `M60 ${mid} C 150 ${mid}, 150 ${cy}, 215 ${cy} `; }
  I.companies.forEach(c => { const p = pos[c.name], cy = 64 + c.col * 128; tree += `M285 ${cy} C 310 ${cy}, 300 ${p[1]}, ${p[0] - 34} ${p[1]} `; });
  I.edges.forEach(e => {
    if (e[0] !== S && e[1] !== S) return; nb.add(e[0]); nb.add(e[1]);
    const a = pos[e[0]], b = pos[e[1]];
    const d = `M${a[0]} ${a[1]} Q ${(a[0]+b[0])/2 + (a[1] === b[1] ? 0 : -60)} ${(a[1]+b[1])/2 + (a[1] === b[1] ? -40 : 0)} ${b[0]} ${b[1]} `;
    if (e[2] === 'supply') sup += d; else if (e[2] === 'rival') riv += d; else stake += d;
  });
  const c = byName[S], G = groups(I, S), cnt = t => (G.find(g => g[0] === t) || [0, []])[1].length;
  const lines = [...new Set(I.edges.filter(e => e[0] === S || e[1] === S).map(e =>
    `<p><b>${esc(e[0])}</b> ${e[2] === 'supply' ? 'supplies' : e[2] === 'rival' ? 'competes with' : 'owns a piece of'} <b>${esc(e[1])}</b></p>`))];
  app.innerHTML = `${industryChips(I, '')}
  <h1>Who supplies whom in ${esc(I.title)}</h1>
  <p class="muted" style="margin:8px 0 20px;font-size:18px">Tap a company to light up its suppliers, customers and rivals. ${I.companies.length} companies, ${I.edges.length} checked links.</p>
  <div class="mapwrap">
    <div class="mapbox"><div class="map" style="aspect-ratio:1000/${H}">
      <svg viewBox="0 0 1000 ${H}" preserveAspectRatio="none" aria-hidden="true">
        <path d="${tree}" fill="none" stroke="#e1e5ec" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
        <path d="${riv}" fill="none" stroke="#8a93a6" stroke-width="1.8" stroke-dasharray="5 5" vector-effect="non-scaling-stroke"/>
        <path d="${stake}" fill="none" stroke="#e4634a" stroke-width="2.2" stroke-dasharray="1 5" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
        <path d="${sup}" fill="none" stroke="#3d6fd8" stroke-width="2.2" vector-effect="non-scaling-stroke"/>
      </svg>
      <div class="root">${esc(I.title)}</div>
      ${I.columns.map((t, i) => `<div class="cat" style="top:${(64 + i * 128) / H * 100}%;background:${COLORS[i]}">${i + 1}. ${esc(t)}</div>`).join('')}
      ${I.companies.map(x => { const p = pos[x.name], on = x.name === S, near = nb.has(x.name);
        return `<button class="node${x.logo ? ' logo' : ''}${x.ticker ? '' : ' priv'}${near ? '' : ' far'}" data-sel="${esc(x.name)}" aria-label="${esc(x.name)}${x.ticker ? ' (' + esc(x.ticker) + ')' : ' (private)'}"
          style="left:${p[0] / 10}%;top:${p[1] / H * 100}%;${on ? `background:${COLORS[x.col]};color:#fff;border-color:${COLORS[x.col]}` : near ? `border-color:${COLORS[x.col]}` : ''}">${x.logo ? `<img src="${esc(x.logo)}" alt="">` : ''}${esc(label(x))}</button>`; }).join('')}
    </div></div>
    <aside class="panel">
      <div style="display:flex;align-items:center;gap:12px">${badge(c, 48)}<div><p class="muted" style="margin:0;font-size:14px;font-weight:800">${c.ticker ? esc(c.ticker) : 'Private company'}</p><h2 style="font-size:28px">${esc(c.name)}</h2></div></div>
      <p style="margin:6px 0 0">${esc(c.role)}</p>
      <p style="margin:10px 0 0;display:flex;flex-wrap:wrap;gap:6px"><span class="tag" style="background:${COLORS[c.col]}">${esc(I.columns[c.col])}</span><span class="sym">${symbolText(c)}</span></p>
      <div class="stats"><div class="stat"><b>${cnt('Gets from')}</b><span>suppliers</span></div><div class="stat"><b>${cnt('Sells to')}</b><span>customers</span></div><div class="stat"><b>${cnt('Competes with')}</b><span>rivals</span></div></div>
      <div class="lines">${lines.slice(0, 7).join('') || '<p class="muted">No checked links yet.</p>'}</div>
      ${lines.length > 7 ? `<p class="muted" style="font-size:13px;margin:6px 0 0">+ ${lines.length - 7} more on the company page</p>` : ''}
      <p style="margin:16px 0 0"><a class="btn" href="#${esc(I.id)}/c/${encodeURIComponent(S)}">Open ${esc(S)}'s page</a></p>
    </aside>
  </div>
  <div class="legend"><span><i style="border-color:#3d6fd8"></i>supplies</span><span><i style="border-color:#8a93a6;border-top-style:dashed"></i>competes</span><span><i style="border-color:#e4634a;border-top-style:dotted"></i>owns a piece of</span><span>Dashed outline = private company, no stock symbol</span></div>`;
  app.querySelectorAll('[data-sel]').forEach(b => b.onclick = () => { sel[I.id] = b.dataset.sel; viewMap(I); });
}

function viewList(I, q = '') {
  const draw = () => {
    const s = q.trim().toLowerCase();
    const list = I.companies.filter(c => !s || (c.name + ' ' + c.role + ' ' + c.ticker).toLowerCase().includes(s));
    app.querySelector('.grid').innerHTML = list.map(c => `<a class="card" href="#${esc(I.id)}/c/${encodeURIComponent(c.name)}">${badge(c, 40)}<span><b>${esc(c.name)}</b><small>${esc(c.role)}</small><small>${c.ticker ? esc(c.ticker) : 'Private'} · ${esc(I.columns[c.col])}</small></span></a>`).join('') || '<p class="muted">No company matches.</p>';
  };
  app.innerHTML = `${industryChips(I, 'companies')}<h1>${esc(I.title)}: ${I.companies.length} companies</h1>
    <p style="margin:16px 0 0"><label for="q" class="muted" style="display:block;font-weight:700;font-size:14px;margin-bottom:6px">Find a company</label><input id="q" class="search" type="search" placeholder="Name, ticker or what it does" value="${esc(q)}"></p><div class="grid"></div>`;
  app.querySelector('#q').oninput = e => { q = e.target.value; draw(); };
  draw();
}

function finBox(F) {
  if (!F || !F.quarters || !F.quarters.length) return `<section class="box"><h2>Revenue and profit</h2><p class="muted" style="margin:8px 0 0">No quarterly numbers for this company yet.</p></section>`;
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
      <div class="tile"><p class="k">Revenue</p><p class="v">${esc(money(L.revenue, cur))}</p><p class="n ${tone(rc)}">${rc === null ? '' : pctText(rc) + ' vs ' + refName}</p></div>
      <div class="tile ${ni === null ? '' : ni >= 0 ? 'good' : 'bad'}"><p class="k">${ni === null ? 'Net income' : ni >= 0 ? 'Profit' : 'Loss'}</p><p class="v ${tone(ni)}">${esc(money(ni, cur))}</p><p class="n muted" style="font-weight:600">${esc(note)}</p></div>
      <div class="tile"><p class="k">Profit margin</p><p class="v ${tone(m)}">${m === null ? 'n/a' : (m < 0 ? '−' : '') + Math.abs(m).toFixed(1) + '%'}</p><p class="n muted" style="font-weight:600">kept from each dollar of sales</p></div>
    </div>
    <div class="bars">${bars}</div>
    <div class="key"><span><i style="background:var(--rev)"></i>Revenue</span><span><i style="background:var(--good-bar)"></i>Profit</span><span><i style="background:var(--bad-bar)"></i>Loss</span><span>Quarters are named by the month they ended. Source: <a href="${safeUrl(F.url)}" target="_blank" rel="noopener">${esc(F.source)}</a></span></div></section>`;
}

function chart(el, c) {
  if (!c.ticker) { el.innerHTML = `<h2>Share price</h2><p class="muted" style="margin:8px 0 0">${esc(c.name)} has no stock symbol, so there is no share price to chart.</p>`; return; }
  el.innerHTML = `<div class="row"><h2>Share price</h2><span class="muted" style="font-size:14px;font-weight:700">${esc(c.ticker)}</span></div><div class="tv"><div class="tradingview-widget-container" style="height:100%;width:100%"><div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div></div></div>`;
  const s = document.createElement('script');
  s.src = 'https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js'; s.async = true;
  s.textContent = JSON.stringify({autosize: true, symbol: tvSymbol(c.ticker), interval: 'D', range: '12M', timezone: 'Etc/UTC', theme: 'light', style: '3',
    locale: 'en', allow_symbol_change: false, hide_side_toolbar: true, hide_volume: true, save_image: false, support_host: 'https://www.tradingview.com'});
  el.querySelector('.tradingview-widget-container').appendChild(s);
}

function newsList(items, I) {
  return items.length ? items.map(n => `<article><p class="date">${esc(n[0].slice(0, 10))}</p><p class="t"><a href="${safeUrl(n[4])}" target="_blank" rel="noopener">${esc(n[1])}</a></p><p class="date" style="font-weight:600">${esc(n[3])}</p>${
    I && n[2].length ? `<div class="ntags">${n[2].map(t => `<a class="ntag" href="#${esc(I.id)}/c/${encodeURIComponent(t)}">${esc(t)}</a>`).join('')}</div>` : ''}</article>`).join('')
    : '<p class="muted">No news in the last few weeks.</p>';
}

function viewCompany(I, name) {
  const c = I.companies.find(x => x.name === name);
  if (!c) { app.innerHTML = `<p>That company isn't on the ${esc(I.title)} map. <a href="#${esc(I.id)}/companies">See all companies</a></p>`; return; }
  sel[I.id] = name;
  const G = groups(I, name), facts = I.facts.filter(f => f[0] === name), news = I.news.filter(n => n[2].includes(name)).slice(0, 15);
  app.innerHTML = `<a href="#${esc(I.id)}/companies" style="font-weight:700;text-decoration:none">← All ${esc(I.title)} companies</a>
  <div class="head"><div><div style="display:flex;align-items:center;gap:14px">${badge(c, 56)}<h1>${esc(c.name)}</h1></div>
    <p style="margin:6px 0 0;font-size:18px">${esc(c.role)}</p>
    <p style="margin:10px 0 0;display:flex;flex-wrap:wrap;gap:8px"><span class="tag" style="background:${COLORS[c.col]}">${esc(I.columns[c.col])}</span><span class="sym">${symbolText(c)}</span></p></div>
    <a class="btn ghost" href="#${esc(I.id)}">See it on the map</a></div>
  <section class="box" id="chart"></section>
  ${finBox(I.financials[name])}
  ${facts.length ? `<section class="box"><h2>Key facts</h2>${facts.map(f => `<p style="margin:10px 0 0">${esc(f[1])}. <a href="${safeUrl(f[3])}" target="_blank" rel="noopener" style="font-size:13px">${esc(f[2])}</a></p>`).join('')}</section>` : ''}
  <div class="conn">${G.map(g => `<h2>${esc(g[0])}</h2>${g[1].map(([o, verb, es]) => `<div class="item"><p><a class="link" href="#${esc(I.id)}/c/${encodeURIComponent(o)}">${esc(o)}</a> ${esc(verb)}</p>${es.map(e => `<p class="d">${esc(e[3])}${e[6] ? ' (estimate)' : ''} · <a href="${safeUrl(e[5])}" target="_blank" rel="noopener">${esc(e[4])}</a></p>`).join('')}</div>`).join('')}`).join('')
    || '<h2>Connections</h2><p class="muted">No connections checked yet. They appear as filings name them.</p>'}</div>
  <h2 style="margin:26px 0 10px">News</h2><div class="news">${newsList(news)}</div>`;
  chart(app.querySelector('#chart'), c);
}

function viewNews(I) {
  app.innerHTML = `${industryChips(I, 'news')}<h1>${esc(I.title)} news</h1><p class="muted" style="margin:8px 0 18px">Headlines that name a company on the map, newest first. Checked every 10 minutes.</p><div class="news">${newsList(I.news.slice(0, 60), I)}</div>`;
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

// ---------- router ----------
async function route() {
  if (!menu.length) menu = await get('data/industries.json');
  const parts = decodeURIComponent(location.hash.slice(1)).split('/');
  const id = menu.some(m => m.id === parts[0]) ? parts[0] : menu[0].id, sub = parts[1] || '';
  const I = await get(`data/${id}.json`);
  const views = [['', 'Map'], ['companies', 'Companies'], ['news', 'News']].concat(id === 'oil-gas-shipping' ? [['tankers', 'Tankers']] : []);
  tabsEl.innerHTML = views.map(([k, l]) => `<a class="tab" href="#${esc(id)}${k ? '/' + k : ''}" ${(sub === k || (k === 'companies' && sub === 'c')) ? 'aria-current="page"' : ''}>${l}</a>`).join('');
  document.title = `SupplyMap: ${I.title}`;
  if (sub === 'companies') viewList(I);
  else if (sub === 'c') viewCompany(I, parts.slice(2).join('/'));
  else if (sub === 'news') viewNews(I);
  else if (sub === 'tankers') await viewTankers();
  else viewMap(I);
  app.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  if (sub === 'c') scrollTo(0, 0);
}
addEventListener('hashchange', () => route().catch(fail));
function fail(e) { app.innerHTML = `<p>Couldn't load the map data (${esc(e.message)}). Try reloading.</p>`; }
route().catch(fail);
}
