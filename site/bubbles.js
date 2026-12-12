// SupplyMap bubble map: one wavy bubble per stage with logos floating inside; one click zooms
// into a stage and shows every company, with the other stages in a column on the right.
// Works for 3 to 7 stages. Everything is sized in % of the map's width, so zoom never makes logos overlap.
window.SMBubbles = (() => {
const COLORS = ['#3d6fd8', '#1c9c8c', '#6b55d6', '#c77d14', '#e4634a', '#2f8f4e', '#b4447a'];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const initials = n => n.replace(/[^A-Za-z0-9 &]/g, '').split(/\s+/).filter(Boolean).map(w => w[0]).join('').slice(0, 2).toUpperCase() || n.slice(0, 2);

function blobD(seed, ph) {
  const n = 44, P = [];
  for (let i = 0; i < n; i++) {
    const a = i / n * 2 * Math.PI, r = 100 * (1 + 0.045 * Math.sin(7 * a + seed + ph) + 0.03 * Math.sin(11 * a + seed * 1.9 - ph) + 0.035 * Math.sin(3 * a + seed * 0.7 + ph * 0.6));
    P.push([r * Math.cos(a), r * Math.sin(a)]);
  }
  const f = p => p[0].toFixed(1) + ' ' + p[1].toFixed(1);
  let d = 'M' + f(P[0]);
  for (let i = 0; i < n; i++) {
    const p0 = P[(i - 1 + n) % n], p1 = P[i], p2 = P[(i + 1) % n], p3 = P[(i + 2) % n];
    d += ' C' + f([p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]) + ' ' + f([p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]) + ' ' + f(p2);
  }
  return d + 'Z';
}
const BLOBS = [0, 1, 2, 3, 4, 5, 6].map(i => { const s = i * 2.1 + 0.4, a = blobD(s, 0); return {d: a, dv: [a, blobD(s, 2.1), blobD(s, 4.2), a].join(';'), dur: (6.5 + i * 0.7).toFixed(1) + 's'}; });
const blob = (i, cls, fillOp, sw) => `<svg viewBox="-112 -112 224 224" preserveAspectRatio="none" class="${cls || ''}" aria-hidden="true"><path d="${BLOBS[i].d}" fill="${COLORS[i]}" fill-opacity="${fillOp}" stroke="${COLORS[i]}" stroke-width="${sw}" vector-effect="non-scaling-stroke"><animate attributeName="d" dur="${BLOBS[i].dur}" repeatCount="indefinite" values="${BLOBS[i].dv}"/></path></svg>`;

// geometry in a virtual box; narrow = phone-sized map
function geo(n, narrow) {
  if (!narrow) {
    const VW = 1200, VH = 560, rx = Math.min(140, VW / n * 0.97), ry = 108, m = rx + 14, ov = [];
    for (let i = 0; i < n; i++) ov.push([n === 1 ? VW / 2 : m + (VW - 2 * m) * i / (n - 1), i % 2 ? 400 : 140, rx, ry]);
    const dy = Math.min(134, (VH - 40) / Math.max(1, n - 1));
    return {VW, VH, ov, big: [470, 280, 440, 262], bVW: VW, bVH: VH, mini: {x: 1078, y0: 20 + dy / 2, dy, rx: 108, ry: Math.min(58, dy * 0.44)}, tile: 58, slot: 46, fs: 21};
  }
  const ov = []; for (let i = 0; i < n; i++) ov.push([i % 2 ? 234 : 126, 92 + i * 158, 114, 76]);
  return {VW: 360, VH: 184 + (n - 1) * 158, ov, big: [180, 210, 174, 204], bVW: 360, bVH: 420, tile: 48, slot: 36, fs: 16};
}

function mount(host, I, opt) {
  const S = {stg: opt.stage >= 0 ? opt.stage : -1, focus: '', pick: opt.pick || '', narrow: null};
  const n = I.columns.length, byName = Object.fromEntries(I.companies.map(c => [c.name, c]));
  const of = i => I.companies.filter(c => c.col === i).sort((a, b) => (b.logo ? 1 : 0) - (a.logo ? 1 : 0));
  const pc = (v, W) => (v / W * 100).toFixed(3) + '%';
  const cq = (px, W) => (px / W * 100).toFixed(3) + 'cqw';
  const logo = (c, px, W) => c.logo
    ? `<span class="lb img"><img src="${esc(c.logo)}" alt="" loading="lazy"></span>`
    : `<span class="lb" style="background:${COLORS[c.col]};font-size:${cq(px * 0.38, W)}">${esc(initials(c.name))}</span>`;
  const links = name => {
    const rel = {}, kinds = {};
    if (!name) return {rel, kinds};
    I.edges.forEach(e => { if (e[0] !== name && e[1] !== name) return; const o = e[0] === name ? e[1] : e[0]; rel[o] = 1; (kinds[o] = kinds[o] || {})[e[2]] = 1; });
    return {rel, kinds};
  };

  function overview(G) {
    const bubbles = I.columns.map((name, i) => {
      const [cx, cy, rx, ry] = G.ov[i], list = of(i), k = list.length <= 3 ? 1 : 3;
      const slots = [[50, 20], [24, 77], [76, 77]].map((sp, j) => {
        if (j >= list.length && list.length <= 3) return '';
        let items = '';
        for (let m = 0; m < k; m++) {
          if (k > 1 && j + m * 3 >= list.length) break;   // no company twice at once
          const c = list[k > 1 ? j + m * 3 : j % list.length];
          items += `<span class="${k > 1 ? 'cyc' : ''}" style="${k > 1 ? 'animation-delay:' + (m * 3 + j * 0.9 + i * 0.35 - 9).toFixed(2) + 's' : ''}">${logo(c, G.slot, G.VW)}</span>`;
        }
        return `<span class="slot" style="left:${sp[0]}%;top:${sp[1]}%;width:${(G.slot / (2 * rx) * 100).toFixed(2)}%">${items}</span>`;
      }).join('');
      return `<button class="bub" data-stage="${i}" aria-label="Open ${esc(name)}, ${list.length} companies"
        style="left:${pc(cx - rx, G.VW)};top:${pc(cy - ry, G.VH)};width:${pc(2 * rx, G.VW)};height:${pc(2 * ry, G.VH)};animation-delay:${i * 55}ms">${blob(i, 'bf', '.07', 3)}
        <span class="bt"><b style="font-size:${cq(G.fs, G.VW)}">${esc(name)}</b><small style="font-size:${cq(G.fs * 0.62, G.VW)}">${list.length} companies</small></span>${slots}</button>`;
    }).join('');
    let flow = '';
    for (let i = 0; i + 1 < n; i++) {
      const a = G.ov[i], b = G.ov[i + 1], dx = b[0] - a[0], dy = b[1] - a[1];
      const ta = 1 / Math.hypot(dx / a[2], dy / a[3]), tb = 1 / Math.hypot(dx / b[2], dy / b[3]);
      const x1 = a[0] + dx * ta * 1.04, y1 = a[1] + dy * ta * 1.04, x2 = b[0] - dx * tb * 1.1, y2 = b[1] - dy * tb * 1.1;
      const bend = S.narrow ? 0 : 0.12;
      flow += `M${x1.toFixed(1)} ${y1.toFixed(1)} Q${((x1 + x2) / 2 - dy * bend).toFixed(1)} ${((y1 + y2) / 2 + dx * bend).toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)} `;
    }
    return `<div class="bm" style="aspect-ratio:${G.VW}/${G.VH}">
      <svg class="flow" viewBox="0 0 ${G.VW} ${G.VH}" aria-hidden="true"><defs><marker id="bmArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#c9cfdb"/></marker></defs><path d="${flow}" marker-end="url(#bmArrow)"/></svg>${bubbles}</div>
      <p class="bm-hint">${S.narrow ? 'Tap a bubble to zoom into that stage.' : 'Click a bubble to zoom into that stage. Arrows show which way the goods flow.'}</p>`;
  }

  function stage(G, st) {
    const [bx, by, brx, bry] = G.big, o = G.ov[st], list = of(st), k = list.length, pos = {};
    list.forEach((c, i) => { const r = k <= 4 ? 0.62 : 0.36 + 0.56 * Math.sqrt((i + 0.5) / k), a = i * 2.39996 + 0.6; pos[c.name] = [50 + 45 * r * Math.cos(a), 50 + 43 * r * Math.sin(a)]; });
    S.pos = pos; S.G = G; S.st = st;
    const tw = (G.tile / (2 * brx) * 100).toFixed(2) + '%';
    const tiles = list.map((c, i) => { const p = pos[c.name], d = opt.dayOf(c);
      return `<div class="tw" style="left:${p[0].toFixed(2)}%;top:${p[1].toFixed(2)}%;width:${tw};animation-delay:${120 + i * 22}ms">
        <button class="tl" data-name="${esc(c.name)}" aria-label="${esc(c.name)}${c.ticker ? ', ' + esc(c.ticker) : ''}, ${esc(d.txt)}">${logo(c, G.tile, G.bVW)}
        <span class="tip ${p[1] < 22 ? 'below' : ''}"><b>${esc(c.name)}</b><span class="${d.cls}">${esc(d.txt)}</span></span></button></div>`; }).join('');
    const others = I.columns.map((x, i) => i).filter(i => i !== st);
    const big = `<div class="bigw" style="left:${pc(bx - brx, G.bVW)};top:${pc(by - bry, G.bVH)};width:${pc(2 * brx, G.bVW)};height:${pc(2 * bry, G.bVH)};--dx:${S.narrow ? 0 : ((o[0] - bx) / (2 * brx) * 100).toFixed(1)}%;--dy:${S.narrow ? 0 : ((o[1] - by) / (2 * bry) * 100).toFixed(1)}%;--sc:${S.narrow ? 0.6 : (o[2] / brx).toFixed(3)}">
      ${blob(st, '', '.05', 3.5)}<div class="bigt"><h2 style="font-size:${cq(S.narrow ? 19 : 32, G.bVW)}">${esc(I.columns[st])}</h2><p style="font-size:${cq(S.narrow ? 12 : 14, G.bVW)}">${k} companies</p></div>${tiles}</div>`;
    const lines = `<svg class="lines" viewBox="0 0 ${G.bVW} ${G.bVH}" aria-hidden="true"><path class="riv"/><path class="stk"/><path class="sup"/></svg>`;
    let minis = '';
    if (!S.narrow) {
      const mg = G.mini;
      minis = others.map((kk, idx) => { const y = mg.y0 + idx * mg.dy;
        return `<button class="mini" data-stage="${kk}" aria-label="Open ${esc(I.columns[kk])}" style="left:${pc(mg.x - mg.rx, G.VW)};top:${pc(y - mg.ry, G.VH)};width:${pc(2 * mg.rx, G.VW)};height:${pc(2 * mg.ry, G.VH)};animation-delay:${160 + idx * 45}ms">${blob(kk, 'bf', '.07', 2.5)}
          <span class="bt"><b style="font-size:${cq(15, G.VW)}">${esc(I.columns[kk])}</b><small style="font-size:${cq(12, G.VW)}" data-count="${of(kk).length} companies">${of(kk).length} companies</small><span class="partners"></span></span></button>`; }).join('');
    }
    const chips = S.narrow ? `<p class="bm-sub">Other stages</p><div class="mchips">${others.map(kk => `<button class="mchip" data-stage="${kk}" style="--c:${COLORS[kk]}"><span class="partners"></span>${esc(I.columns[kk])} <small data-count="${of(kk).length}">${of(kk).length}</small></button>`).join('')}</div>` : '';
    return `<button class="back" data-back>← All stages</button>
      <div class="bm open" style="aspect-ratio:${G.bVW}/${G.bVH}">${lines}${big}${minis}<div class="card-slot"></div></div>${chips}
      <div class="card-below"></div>
      <p class="bm-hint">${S.narrow ? "Tap a logo for its name, today's move and links." : "Point at a logo for its name and today's move. Click it for a preview."}</p>
      <div class="legend"><span><i style="border-color:#3d6fd8"></i>supplies</span><span><i style="border-color:#8a93a6;border-top-style:dashed"></i>competes</span><span><i style="border-color:#e4634a;border-top-style:dotted"></i>owns a piece of</span></div>`;
  }

  // light up one company's links without redrawing (so nothing re-animates)
  function setFocus(name) {
    S.focus = name;
    const {rel, kinds} = links(name), G = S.G, st = S.st;
    host.querySelectorAll('.tl').forEach(b => { const nm = b.dataset.name;
      b.classList.toggle('me', nm === name); b.classList.toggle('dim', !!name && nm !== name && !rel[nm]); });
    const [bx, by, brx, bry] = G.big, tx = nm => { const p = S.pos[nm]; return [bx - brx + p[0] / 100 * 2 * brx, by - bry + p[1] / 100 * 2 * bry]; };
    const d = {supply: '', rival: '', stake: ''}, seen = {};
    if (name && S.pos[name]) {
      const a = tx(name), others = I.columns.map((x, i) => i).filter(i => i !== st);
      Object.keys(rel).forEach(o => { const c = byName[o]; if (!c) return; let b, key;
        if (c.col === st) { b = tx(o); key = o; }
        else { if (S.narrow) return; const mg = G.mini; b = [mg.x - mg.rx * 0.95, mg.y0 + others.indexOf(c.col) * mg.dy]; key = 'stage' + c.col; }
        Object.keys(kinds[o]).forEach(kd => { if (seen[key + kd]) return; seen[key + kd] = 1;
          d[kd] += `M${a[0].toFixed(1)} ${a[1].toFixed(1)} Q${((a[0] + b[0]) / 2).toFixed(1)} ${((a[1] + b[1]) / 2 - Math.min(60, Math.abs(b[0] - a[0]) * 0.12)).toFixed(1)} ${b[0].toFixed(1)} ${b[1].toFixed(1)} `; }); });
    }
    const svg = host.querySelector('svg.lines');
    if (svg) { svg.querySelector('.sup').setAttribute('d', d.supply); svg.querySelector('.riv').setAttribute('d', d.rival); svg.querySelector('.stk').setAttribute('d', d.stake); }
    host.querySelectorAll('[data-stage]').forEach(m => { if (!m.matches('.mini,.mchip')) return;
      const kk = +m.dataset.stage, partners = of(kk).filter(c => rel[c.name]);
      m.classList.toggle('hot', partners.length > 0);
      const cnt = m.querySelector('[data-count]'); cnt.textContent = partners.length ? partners.length + ' linked' : cnt.dataset.count;
      m.querySelector('.partners').innerHTML = partners.slice(0, 3).map(c => `<span class="pl">${logo(c, 26, S.G.VW)}</span>`).join(''); });
  }

  function card(name) {
    host.querySelector('.card-slot').innerHTML = ''; host.querySelector('.card-below').innerHTML = '';
    if (!name) return;
    const c = byName[name], {rel} = links(name), d = opt.dayOf(c), p = opt.priceOf(c);
    const n = (t, f) => [...new Set(I.edges.filter(f).map(e => e[0] === name ? e[1] : e[0]))].length;
    const counts = [[n('s', e => e[2] === 'supply' && e[1] === name), 'suppliers'], [n('c', e => e[2] === 'supply' && e[0] === name), 'customers'], [n('r', e => e[2] === 'rival' && (e[0] === name || e[1] === name)), 'rivals']];
    const html = `<div class="pcard" role="dialog" aria-label="${esc(name)} preview">
      <div class="ph">${opt.badge(c, 44)}<div><p class="tk">${c.ticker ? esc(c.ticker) : 'Private company'}</p><p class="nm">${esc(name)}</p></div><button class="x" data-close aria-label="Close preview">×</button></div>
      <p class="pp">${p ? `<b>${p.big}</b>` : ''}<span class="${d.cls}">${esc(d.txt)}</span></p>${p && p.small ? `<p class="loc">${esc(p.small)}</p>` : ''}
      <p class="role">${esc(c.role)}</p>
      <div class="pst">${counts.map(([v, l]) => `<div><b>${v}</b><span>${l}</span></div>`).join('')}</div>
      <a class="btn" href="#${esc(I.id)}/c/${encodeURIComponent(name)}">Open ${esc(name)}'s page</a></div>`;
    if (S.narrow) { host.querySelector('.card-below').innerHTML = html; }
    else {
      const G = S.G, [bx, by, brx, bry] = G.big, q = S.pos[name], a = [bx - brx + q[0] / 100 * 2 * brx, by - bry + q[1] / 100 * 2 * bry], left = a[0] > G.VW * 0.45;
      host.querySelector('.card-slot').innerHTML = `<div class="anchor" style="top:${pc(Math.max(20, Math.min(G.VH - 300, a[1] - 120)), G.VH)};${left ? 'right:' + pc(G.VW - (a[0] - G.tile * 0.9), G.VW) : 'left:' + pc(a[0] + G.tile * 0.9, G.VW)}">${html}</div>`;
    }
    host.querySelector('[data-close]').onclick = () => { S.pick = ''; card(''); setFocus(''); };
  }

  function draw(anim) {
    S.narrow = host.clientWidth < 680;
    const G = geo(n, S.narrow);
    host.classList.remove('out');
    host.innerHTML = S.stg < 0 ? overview(G) : stage(G, S.stg);
    host.querySelectorAll('[data-stage]').forEach(b => b.onclick = () => { S.stg = +b.dataset.stage; S.pick = ''; draw(); });
    const back = host.querySelector('[data-back]');
    if (back) back.onclick = () => { host.classList.add('out'); setTimeout(() => { S.stg = -1; S.pick = ''; draw(); }, 170); };
    host.querySelectorAll('.tl').forEach(b => {
      const nm = b.dataset.name;
      b.onmouseenter = b.onfocus = () => setFocus(nm);
      b.onmouseleave = b.onblur = () => setFocus(S.pick);
      b.onclick = () => { S.pick = nm; setFocus(nm); card(nm); };
    });
    if (S.stg >= 0 && S.pick) { setFocus(S.pick); card(S.pick); }
  }
  draw();
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => { if ((host.clientWidth < 680) !== S.narrow) draw(); });
    ro.observe(host);
  }
  return {open: i => { S.stg = i; draw(); }};
}
return {mount, COLORS};
})();
