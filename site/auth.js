// SupplyMap accounts: email sign-in links (no passwords), plan from Supabase, watchlist synced across devices.
// Uses only the public (publishable) key; each user's data is protected by row-level security in the database.
window.SMAuth = (() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const S = {db: null, user: null, profile: null, C: {}, subs: []};
  const emit = () => { paint(); S.subs.forEach(f => { try { f(); } catch (e) { /* ignore */ } }); };

  function loadLib() {
    if (window.supabase) return Promise.resolve();
    return new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/dist/umd/supabase.min.js';
      s.onload = ok; s.onerror = no; document.head.appendChild(s);
    });
  }

  async function loadProfile() {
    if (!S.user) { S.profile = null; return; }
    const {data} = await S.db.from('profiles').select('plan, pro_until, email_alerts').eq('id', S.user.id).maybeSingle();
    S.profile = data || {plan: 'free'};
  }

  const forgetWelcome = () => { try { if (S.user && !isPro()) localStorage.removeItem('supplymap.welcomed.' + S.user.id); } catch (e) { /* ignore */ } };
  const isPro = () => !!S.profile && ['pro', 'team'].includes(S.profile.plan) && (!S.profile.pro_until || new Date(S.profile.pro_until) > new Date(Date.now() - 864e5));
  const gating = () => !!S.C.pro_gating;

  // ---------- watchlist sync ----------
  async function pullWatch(local) {
    if (!S.user) return local;
    const {data, error} = await S.db.from('watchlist').select('industry, name');
    if (error) return local;
    const key = w => w.id + '|' + w.name, remote = data.map(r => ({id: r.industry, name: r.name}));
    const have = new Set(remote.map(key)), extra = local.filter(w => !have.has(key(w)));
    if (extra.length) await S.db.from('watchlist').insert(extra.map(w => ({industry: w.id, name: w.name})));
    return remote.concat(extra);
  }
  function pushWatch(id, name, on) {
    if (!S.user) return;
    (on ? S.db.from('watchlist').insert({industry: id, name}) : S.db.from('watchlist').delete().eq('industry', id).eq('name', name)).then(() => {});
  }

  // ---------- header button and panel ----------
  function paint() {
    const el = document.getElementById('acct'); if (!el) return;
    if (!S.ready) { el.innerHTML = ''; return; }
    el.innerHTML = S.user
      ? `<button class="acct-btn" id="acctOpen" aria-haspopup="dialog">${isPro() ? '<span class="pro-dot">Pro</span>' : ''}${esc(S.user.email.split('@')[0])}</button>`
      : `<button class="acct-btn" id="acctOpen" aria-haspopup="dialog">Sign in</button>`;
    el.querySelector('#acctOpen').onclick = async () => { if (await connect()) openPanel(); };
    ribbon();
  }

  // ---------- the Pro / Team bandana in the corner, and a one-time welcome ----------
  const plan = () => isPro() ? (S.profile.plan === 'team' ? 'team' : 'pro') : 'free';
  const anim = (k, dur) => `<animate attributeName="d" dur="${dur}" repeatCount="indefinite" values="${window.SM_BAND[k + 'v']}"/>`;
  const defs = '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><linearGradient id="smPurple" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9b88ff"/><stop offset=".5" stop-color="#6b55d6"/><stop offset="1" stop-color="#4b36b8"/></linearGradient><linearGradient id="smGold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0b0"/><stop offset=".45" stop-color="#f2c14e"/><stop offset="1" stop-color="#c58a1c"/></linearGradient></defs></svg>';
  function ribbon() {
    const P = plan(), B = window.SM_BAND;
    document.body.classList.toggle('has-band', P !== 'free');
    let r = document.getElementById('smBand');
    if (P === 'free' || !B) { if (r) r.remove(); return; }
    if (r && r.dataset.plan === P) return;
    if (r) r.remove();
    r = document.createElement('div'); r.id = 'smBand'; r.dataset.plan = P;
    const team = P === 'team';
    r.innerHTML = defs + `<svg class="sm-band" role="img" aria-label="${team ? 'Team' : 'Pro'} plan" viewBox="0 0 90 90" width="92" height="92"><g transform="translate(62 28) rotate(45)">
      <path d="${B.d}" fill="rgba(29,36,51,.18)" transform="translate(0 2.5)">${anim('d', '2.6s')}</path>
      <path d="${B.d}" fill="url(#${team ? 'smGold' : 'smPurple'})">${anim('d', '2.6s')}</path>
      <path d="${B.h}" fill="none" stroke="#fff" stroke-opacity=".38" stroke-width="1.2">${anim('h', '2.6s')}</path>
      <text x="0" y="4.2" text-anchor="middle" style="font:800 11px Nunito,sans-serif;letter-spacing:1.6px" fill="${team ? '#4a3200' : '#fff'}">${team ? 'TEAM' : 'PRO'}</text></g></svg>`;
    document.body.appendChild(r);
    const key = 'supplymap.welcomed.' + S.user.id;
    let seen = ''; try { seen = localStorage.getItem(key) || ''; } catch (e) { /* private mode */ }
    if (seen !== P) { try { localStorage.setItem(key, P); } catch (e) { /* ignore */ } party(P); }
  }
  function party(P) {
    const B = window.SM_BAND, team = P === 'team';
    const cs = team ? ['#f2c14e', '#e0a526', '#fff3c4', '#6b55d6', '#1f9d55'] : ['#6b55d6', '#8f7bff', '#c9bfff', '#f2c14e', '#3d6fd8'];
    let conf = '';
    for (let i = 0; i < 34; i++) conf += `<span style="position:absolute;top:-24px;left:${(i * 29 + 7) % 100}%;width:${6 + i % 3 * 3}px;height:${10 + i % 4 * 3}px;border-radius:${i % 5 === 0 ? '50%' : '2px'};background:${cs[i % cs.length]};animation:smFall ${(1.9 + (i % 6) * 0.32).toFixed(2)}s cubic-bezier(.3,.6,.5,1) ${((i % 9) * 0.11).toFixed(2)}s both"></span>`;
    const perks = team ? ['Portfolio exposure: what your holdings share', 'Alerts when a supplier or customer changes', 'Slack and Teams alerts, plus a data feed']
      : ['All 5 industries and 214 companies', 'Watchlist synced to your account', 'News and filings for every company'];
    const d = document.createElement('div');
    d.className = 'sm-party'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', team ? 'Welcome to Team' : "You're Pro now");
    d.innerHTML = `<div class="sm-conf" aria-hidden="true">${conf}</div><div class="sm-pop">
      <div style="position:relative;margin-top:14px"><svg viewBox="-56 -17 112 34" width="100%" height="76" aria-hidden="true" style="display:block">
      <path d="${B.d}" fill="url(#${team ? 'smGold' : 'smPurple'})">${anim('d', '2.2s')}</path>
      <path d="${B.h}" fill="none" stroke="#fff" stroke-opacity=".4" stroke-width="1">${anim('h', '2.2s')}</path></svg>
      <span aria-hidden="true" class="sm-word" style="color:${team ? '#4a3200' : '#fff'}">${team ? 'TEAM' : 'PRO'}</span></div>
      <div style="padding:4px 26px 0"><h2>${team ? 'Welcome to Team' : "You're Pro now"}</h2>
      <p class="muted">${team ? 'See what sits behind everything you own.' : 'Every company, every connection, each with its source.'}</p>
      <ul>${perks.map(k => `<li><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#e8f5ef"/><path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke="#1f9d55" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>${esc(k)}</li>`).join('')}</ul>
      <button class="btn sm-go" style="${team ? 'background:#e0a526;color:#3b2800' : ''}">Start exploring</button></div></div>`;
    document.body.appendChild(d);
    const close = () => d.remove();
    d.querySelector('.sm-go').onclick = close; d.onclick = e => { if (e.target === d) close(); };
    d.querySelector('.sm-go').focus();
  }

  function openPanel() {
    let d = document.getElementById('acctDlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'acctDlg'; d.className = 'acct-dlg'; document.body.appendChild(d); }
    if (S.user) {
      const p = S.profile || {};
      d.innerHTML = `<form method="dialog"><button class="x" aria-label="Close">×</button></form>
        <h2>Your account</h2><p class="muted">${esc(S.user.email)}</p>
        <p><b>Plan:</b> ${isPro() ? 'Pro' + (p.pro_until ? `, renews or ends ${esc(new Date(p.pro_until).toLocaleDateString())}` : '') : 'Free'}</p>
        ${isPro() ? '' : '<p><a class="btn" href="#pricing" id="toPricing">See Pro</a></p>'}
        <label class="chk"><input type="checkbox" id="alerts" ${p.email_alerts !== false ? 'checked' : ''}> Email me when a company on my watchlist changes</label>
        <p class="muted" style="font-size:13px">Your watchlist is saved to your account and shows on every device you sign in on.</p>
        <p><button class="btn ghost" id="out">Sign out</button></p>`;
      d.querySelector('#out').onclick = async () => { await S.db.auth.signOut(); d.close(); };
      const tp = d.querySelector('#toPricing'); if (tp) tp.onclick = () => d.close();
      d.querySelector('#alerts').onchange = async e => {
        await S.db.from('profiles').update({email_alerts: e.target.checked}).eq('id', S.user.id);
        if (S.profile) S.profile.email_alerts = e.target.checked;
      };
    } else {
      d.innerHTML = `<form method="dialog"><button class="x" aria-label="Close">×</button></form>
        <h2>Sign in to SupplyMap</h2><p class="muted">No password. We email you a link; click it and you're in.</p>
        <form id="signin"><label for="em" class="muted" style="display:block;font-weight:700;font-size:14px;margin-bottom:6px">Email</label>
        <input id="em" class="search" type="email" required autocomplete="email" placeholder="you@example.com" style="max-width:none">
        <p><button class="btn" type="submit">Email me a sign-in link</button></p></form><p id="msg" class="muted" role="status"></p>
        <p class="muted" style="font-size:13px">Paid for Pro? Use the same email you paid with.</p>`;
      d.querySelector('#signin').onsubmit = async e => {
        e.preventDefault();
        const email = d.querySelector('#em').value.trim(), msg = d.querySelector('#msg');
        msg.textContent = 'Sending…';
        const {error} = await S.db.auth.signInWithOtp({email, options: {emailRedirectTo: location.origin + location.pathname}});
        msg.textContent = error ? 'Could not send the link: ' + error.message : `Check ${email} for your sign-in link. You can close this.`;
      };
    }
    if (!d.open) d.showModal();
  }

  // checkout links carry the signed-in email, so the payment lands on the right account
  const checkout = url => {
    if (!url || !S.user) return url;
    try { const u = new URL(url); u.searchParams.set('customer_email', S.user.email); return u.toString(); } catch (e) { return url; }
  };

  // The sign-in library (~50 KB) loads only for visitors who are signed in, arriving from a sign-in link, or clicking Sign in.
  async function connect() {
    if (S.db) return true;
    try { await loadLib(); } catch (e) { return false; }
    S.db = window.supabase.createClient(S.C.supabase_url, S.C.supabase_key, {auth: {flowType: 'pkce', detectSessionInUrl: true, persistSession: true}});
    const {data} = await S.db.auth.getSession();
    S.user = data.session ? data.session.user : null;
    await loadProfile(); forgetWelcome(); emit();
    if (location.search.includes('code=')) history.replaceState(null, '', location.pathname + location.hash);
    S.db.auth.onAuthStateChange(async (_ev, session) => {
      const u = session ? session.user : null;
      if ((u && u.id) === (S.user && S.user.id)) return;
      S.user = u; await loadProfile(); forgetWelcome(); emit();
    });
    return true;
  }
  function hasSession() {
    try { for (let i = 0; i < localStorage.length; i++) if (/^sb-.*-auth-token/.test(localStorage.key(i))) return true; } catch (e) { /* storage blocked */ }
    return false;
  }
  async function init() {
    try { S.C = await fetch('config.json', {cache: 'no-cache'}).then(r => r.json()); } catch (e) { S.C = {}; }
    if (!S.C.supabase_url || !S.C.supabase_key) return;
    S.ready = true;
    if (hasSession() || /[?&]code=/.test(location.search)) await connect();
    else emit();
  }
  const ready = init();

  return {ready, isPro, gating, pullWatch, pushWatch, checkout, open: async () => { if (await connect()) openPanel(); },
    user: () => S.user, onChange: f => S.subs.push(f)};
})();
